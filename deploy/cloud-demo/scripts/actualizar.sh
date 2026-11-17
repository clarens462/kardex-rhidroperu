#!/usr/bin/env bash
# Actualización reversible a la versión del checkout actual (hacer antes `git checkout <commit revisado>` en el repositorio).
# Respalda, construye imágenes con la nueva etiqueta (las anteriores se conservan) y se niega si la versión trae migraciones:
# esas requieren su procedimiento revisado (README_DEPLOY.md §5). Si la nueva versión no queda sana, vuelve sola a la anterior.
. "$(dirname "$0")/comun.sh"
exigir_docker
ANTERIOR="$(sed -n 's/^KARDEX_DEMO_VERSION=//p' .env)"
NUEVA="$(git -C ../.. rev-parse --short HEAD)"
[[ "$NUEVA" != "$ANTERIOR" ]] || falla "El checkout ya es la versión instalada ($ANTERIOR)."
msg "Actualizando $ANTERIOR -> $NUEVA"
scripts/respaldar.sh
KARDEX_DEMO_VERSION="$NUEVA" "${DC[@]}" build api web
cabeza="$(KARDEX_DEMO_VERSION="$NUEVA" "${DC[@]}" run --rm --no-deps -T --entrypoint python api -c \
  'from alembic.config import Config; from alembic.script import ScriptDirectory; print(ScriptDirectory.from_config(Config("alembic.ini")).get_current_head())')"
actual="$("${DC[@]}" exec -T db sh -c 'PGPASSWORD="$(cat /run/secrets/postgres_superuser)" psql -h 127.0.0.1 -U postgres -d kardex_demo -At -c "SELECT version_num FROM alembic_version"')"
[[ "$cabeza" == "$actual" ]] || falla "La versión $NUEVA trae migraciones ($actual -> $cabeza): aplicar su procedimiento revisado. No se cambió nada en ejecución."
printf '%s\n' "$ANTERIOR" > .version_anterior
sed -i "s/^KARDEX_DEMO_VERSION=.*/KARDEX_DEMO_VERSION=$NUEVA/" .env
# shellcheck disable=SC2046
"${DC[@]}" $(con_tunel) up -d api web
if (esperar_sano api 240 && esperar_sano web 120 && scripts/estado.sh); then
  msg "Actualizado a $NUEVA. Reversión: scripts/revertir.sh"
else
  msg "La versión $NUEVA no quedó sana: volviendo a $ANTERIOR"; scripts/revertir.sh; exit 1
fi
