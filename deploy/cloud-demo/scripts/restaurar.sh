#!/usr/bin/env bash
# Recuperación de la DEMO desde un respaldo de respaldar.sh (o del paquete de respaldo_externo.sh ya descifrado). RESPALDO_Y_RECUPERACION.md
#   scripts/restaurar.sh --prueba DIR                 restaura en una base NUEVA temporal, compara conteos y migración, comprueba que cada
#                                                     login de worker GRE entra con su ámbito y la borra (no toca la DEMO)
#   scripts/restaurar.sh --reemplazar DIR --confirmo  respalda el estado actual (si hay base), conserva la base actual renombrada y
#                                                     restaura DIR. También en una máquina nueva sin base (recuperación completa).
# pg_restore no recupera roles ni permisos de la base (CONNECT): `init permisos` los rehace con ./secrets y los archivos de los workers.
. "$(dirname "$0")/comun.sh"
exigir_docker
MODO="${1:-}"; D="${2:-}"; CONF="${3:-}"
[[ "$MODO" == --prueba || "$MODO" == --reemplazar ]] && [[ -d "$D" ]] || falla "Uso: restaurar.sh --prueba DIR | --reemplazar DIR --confirmo"
D="$(realpath "$D")"
(cd "$D" && sha256sum -c --quiet SHA256SUMS) || falla "Respaldo alterado o incompleto: SHA-256 no coincide."
tar -tzf "$D/datos.tar.gz" >/dev/null && tar -tzf "$D/branding.tar.gz" >/dev/null || falla "Archivo de datos dañado."
psql_su() { "${DC[@]}" exec -T db sh -c "PGPASSWORD=\"\$(cat /run/secrets/postgres_superuser)\" $1"; }
existe_base() { [[ "$(psql_su "psql -h 127.0.0.1 -U postgres -d postgres -At -c \"SELECT count(*) FROM pg_database WHERE datname='kardex_demo'\"")" == 1 ]]; }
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
secretos_iguales() {   # sin jwt_secret el recibo de ensayo no valida; sin gre_envoltura la custodia DEMO no se abre
  [[ -f "$D/secretos.sha256" ]] || { msg "  Respaldo sin huellas de secretos (anterior a esta versión): no se comprueban."; return 0; }
  local s; for s in jwt_secret gre_envoltura; do
    [[ "$(grep " $s\$" "$D/secretos.sha256" | cut -d' ' -f1)" == "$(sha256sum "secrets/$s" | cut -d' ' -f1)" ]] || { msg "  secrets/$s no es el del respaldo"; return 1; }
  done
}

"${DC[@]}" up -d db && esperar_sano db

if [[ "$MODO" == --prueba ]]; then
  B="kardex_demo_prueba_$(date +%s)"
  msg "Restaurando en la base temporal $B"
  restaurar_base "$B"
  r=PASS
  comparar "$B" || r=FAIL
  msg "Permisos de conexión de los workers GRE por empresa en $B (ingreso real de cada uno)"
  "${DC[@]}" run --rm init permisos --base "$B" || r=FAIL
  psql_su "psql -h 127.0.0.1 -U postgres -d postgres -c 'DROP DATABASE $B'" >/dev/null
  msg "PRUEBA_DE_RESTAURACION: $r (conteos de $(wc -l < "$D/conteos.txt") tablas, migración y workers GRE; base temporal eliminada)"
  [[ $r == PASS ]]; exit
fi

[[ "$CONF" == --confirmo ]] || falla "Reemplazar exige --confirmo."
secretos_iguales || falla "Copiar en ./secrets los secretos de esta instalación (RESPALDO_Y_RECUPERACION.md §3) antes de restaurar."
if existe_base; then
  msg "1/6 Respaldo previo del estado actual"; scripts/respaldar.sh
  ANTES="kardex_demo_antes_$(date +%Y%m%d%H%M%S)"
else
  msg "1/6 Sin base kardex_demo: recuperación en una máquina nueva (no hay estado previo que respaldar)"; ANTES=""
fi
msg "2/6 Deteniendo API y web"; "${DC[@]}" --profile tunel stop cloudflared web api
msg "3/6 Datos de la aplicación (adjuntos, custodia DEMO, material GRE, logins de workers, logos)"
"${DC[@]}" run --rm --no-deps -T --entrypoint sh api -c 'find /var/lib/kardex -mindepth 1 -delete && tar -xzf - -C /var/lib/kardex' < "$D/datos.tar.gz"
"${DC[@]}" run --rm --no-deps -T --entrypoint sh api -c 'find /opt/kardex/backend/.private_uploads -mindepth 1 -delete && tar -xzf - -C /opt/kardex/backend/.private_uploads' < "$D/branding.tar.gz"
msg "4/6 Roles de PostgreSQL (kardex_app, grupos GRE, workers por empresa) con sus contraseñas"
"${DC[@]}" run --rm init permisos --solo-roles
msg "5/6 Base de datos"
[[ -z "$ANTES" ]] || { msg "    base actual conservada como $ANTES"; psql_su "psql -h 127.0.0.1 -U postgres -d postgres -v ON_ERROR_STOP=1 -c 'ALTER DATABASE kardex_demo RENAME TO $ANTES'" >/dev/null; }
restaurar_base kardex_demo
comparar kardex_demo || falla "Conteos distintos tras restaurar: revisar antes de iniciar${ANTES:+ (la base anterior sigue como $ANTES)}."
"${DC[@]}" run --rm init permisos || falla "Los workers GRE no ingresan a la base restaurada: revisar antes de iniciar."
msg "6/6 Iniciando"; scripts/iniciar.sh
msg "Restauración completa.${ANTES:+ La base anterior quedó como $ANTES (borrarla cuando ya no se necesite).} Comprobar con scripts/estado.sh."
