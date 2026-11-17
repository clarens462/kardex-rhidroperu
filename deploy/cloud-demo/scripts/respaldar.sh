#!/usr/bin/env bash
# Respaldo de la DEMO sin detenerla: volcado consistente de la base (pg_dump), datos de la aplicación, conteos y SHA-256.
# Uso: scripts/respaldar.sh [directorio_destino]   (por defecto /var/backups/kardex-demo). Los secretos NO se incluyen:
# respaldar ./secrets aparte y fuera del servidor (sin gre_envoltura no se abre la custodia DEMO; sin jwt_secret el recibo de ensayo).
. "$(dirname "$0")/comun.sh"
exigir_docker
BASE_DESTINO="${1:-/var/backups/kardex-demo}"
D="$BASE_DESTINO/kardex-demo-$(date +%Y%m%d-%H%M%S)"
umask 077; mkdir -p "$D"
TABLAS="tenants usuarios empresas_gestionadas productos almacenes proyectos stock_almacen lotes consumos_fifo movimientos movimiento_detalles requerimientos ordenes_compra guias_remision gre_outbox_5e gre_externas auditoria"
psql_su() { "${DC[@]}" exec -T db sh -c "PGPASSWORD=\"\$(cat /run/secrets/postgres_superuser)\" $1"; }

msg "Base de datos"
psql_su 'pg_dump -h 127.0.0.1 -U postgres -d kardex_demo -Fc' > "$D/db.dump"
psql_su 'pg_dumpall -h 127.0.0.1 -U postgres --globals-only --no-role-passwords' > "$D/globales.sql"
for t in $TABLAS; do printf '%s %s\n' "$t" "$(psql_su "psql -h 127.0.0.1 -U postgres -d kardex_demo -At -c 'SELECT count(*) FROM $t'")"; done > "$D/conteos.txt"
psql_su "psql -h 127.0.0.1 -U postgres -d kardex_demo -At -c 'SELECT version_num FROM alembic_version'" > "$D/migracion.txt"

msg "Datos de la aplicación (adjuntos, custodia DEMO cifrada, material GRE, logos)"
"${DC[@]}" run --rm --no-deps -T --entrypoint tar api -C /var/lib/kardex -czf - . > "$D/datos.tar.gz"
"${DC[@]}" run --rm --no-deps -T --entrypoint tar api -C /opt/kardex/backend/.private_uploads -czf - . > "$D/branding.tar.gz"
cp .env "$D/version.env"

(cd "$D" && sha256sum db.dump globales.sql conteos.txt migracion.txt datos.tar.gz branding.tar.gz version.env > SHA256SUMS)
msg "Respaldo listo: $D ($(du -sh "$D" | cut -f1)). Copiarlo fuera del servidor. Probarlo con: scripts/restaurar.sh --prueba $D"
