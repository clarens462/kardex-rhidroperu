#!/usr/bin/env bash
# Recuperación de la DEMO desde un respaldo de respaldar.sh.
#   scripts/restaurar.sh --prueba DIR                 restaura en una base NUEVA temporal, compara conteos y la borra (no toca la DEMO)
#   scripts/restaurar.sh --reemplazar DIR --confirmo  respalda el estado actual, conserva la base actual renombrada y restaura DIR
. "$(dirname "$0")/comun.sh"
exigir_docker
MODO="${1:-}"; D="${2:-}"; CONF="${3:-}"
[[ "$MODO" == --prueba || "$MODO" == --reemplazar ]] && [[ -d "$D" ]] || falla "Uso: restaurar.sh --prueba DIR | --reemplazar DIR --confirmo"
D="$(realpath "$D")"
(cd "$D" && sha256sum -c --quiet SHA256SUMS) || falla "Respaldo alterado o incompleto: SHA-256 no coincide."
tar -tzf "$D/datos.tar.gz" >/dev/null && tar -tzf "$D/branding.tar.gz" >/dev/null || falla "Archivo de datos dañado."
psql_su() { "${DC[@]}" exec -T db sh -c "PGPASSWORD=\"\$(cat /run/secrets/postgres_superuser)\" $1"; }
restaurar_base() {   # restaurar_base <nombre_nuevo>
  psql_su "psql -h 127.0.0.1 -U postgres -d postgres -v ON_ERROR_STOP=1 -c 'CREATE DATABASE $1 OWNER kardex_app' -c 'REVOKE ALL ON DATABASE $1 FROM PUBLIC'" >/dev/null
  "${DC[@]}" exec -T db sh -c "PGPASSWORD=\"\$(cat /run/secrets/postgres_superuser)\" pg_restore -h 127.0.0.1 -U postgres -d $1 --exit-on-error" < "$D/db.dump"
}
comparar() {   # comparar <base>
  local t n m dif=0
  while read -r t n; do
    m="$(psql_su "psql -h 127.0.0.1 -U postgres -d $1 -At -c 'SELECT count(*) FROM $t'")"
    [[ "$m" == "$n" ]] || { msg "  $t: respaldo=$n restaurado=$m"; dif=1; }
  done < "$D/conteos.txt"
  [[ "$(psql_su "psql -h 127.0.0.1 -U postgres -d $1 -At -c 'SELECT version_num FROM alembic_version'")" == "$(cat "$D/migracion.txt")" ]] || dif=1
  return $dif
}

if [[ "$MODO" == --prueba ]]; then
  B="kardex_demo_prueba_$(date +%s)"
  msg "Restaurando en la base temporal $B"
  restaurar_base "$B"
  if comparar "$B"; then r=PASS; else r=FAIL; fi
  psql_su "psql -h 127.0.0.1 -U postgres -d postgres -c 'DROP DATABASE $B'" >/dev/null
  msg "PRUEBA_DE_RESTAURACION: $r (conteos de $(wc -l < "$D/conteos.txt") tablas y migración; base temporal eliminada)"
  [[ $r == PASS ]]; exit
fi

[[ "$CONF" == --confirmo ]] || falla "Reemplazar exige --confirmo."
msg "1/5 Respaldo previo del estado actual"; scripts/respaldar.sh
ANTES="kardex_demo_antes_$(date +%Y%m%d%H%M%S)"
msg "2/5 Deteniendo API y web"; "${DC[@]}" --profile tunel stop cloudflared web api
msg "3/5 Base actual conservada como $ANTES; restaurando"
psql_su "psql -h 127.0.0.1 -U postgres -d postgres -v ON_ERROR_STOP=1 -c 'ALTER DATABASE kardex_demo RENAME TO $ANTES'" >/dev/null
restaurar_base kardex_demo
comparar kardex_demo || falla "Conteos distintos tras restaurar: revisar antes de iniciar (la base anterior sigue como $ANTES)."
msg "4/5 Datos de la aplicación"
"${DC[@]}" run --rm --no-deps -T --entrypoint sh api -c 'find /var/lib/kardex -mindepth 1 -delete && tar -xzf - -C /var/lib/kardex' < "$D/datos.tar.gz"
"${DC[@]}" run --rm --no-deps -T --entrypoint sh api -c 'find /opt/kardex/backend/.private_uploads -mindepth 1 -delete && tar -xzf - -C /opt/kardex/backend/.private_uploads' < "$D/branding.tar.gz"
msg "5/5 Iniciando"; scripts/iniciar.sh
msg "Restauración completa. La base anterior quedó como $ANTES (borrarla cuando ya no se necesite)."
