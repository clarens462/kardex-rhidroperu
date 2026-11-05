#!/usr/bin/env bash
# Restore an encrypted Kardex backup into a NEW, EMPTY database (never over the live one). Needs the client private key.
# Usage: restore.sh <kardex-*.tar.gpg> <new_database_name> [storage_target_dir]
set -euo pipefail
umask 077
F=$1; NEWDB=$2; STG=${3:-}
[[ "$NEWDB" =~ ^[a-z][a-z0-9_]{2,40}$ ]] || { echo "nombre de base inválido"; exit 2; }
HELPER=$(cd "$(dirname "$0")" && pwd)/restore_archive.py
"${PYTHON:-python3}" "$HELPER" "$F" --verify-encrypted
if [ -n "$STG" ] && [ -e "$STG" ]; then
  echo "el destino de storage ya existe: no se sobrescribe"; exit 3
fi
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
gpg --batch -o "$W/bundle.tar" -d "$F"
"${PYTHON:-python3}" "$HELPER" "$W/bundle.tar" "$W/content" --bundle
"${PYTHON:-python3}" "$HELPER" "$W/content/storage.tar" "$W/storage-validation" --check-only
psqlc(){ "${PSQL:-psql}" ${PGHOST:+-h "$PGHOST"} ${PGPORT:+-p "$PGPORT"} -U "${PGUSER:-postgres}" -v ON_ERROR_STOP=1 -q "$@"; }
[ "$(psqlc -d postgres -tAc "SELECT count(*) FROM pg_database WHERE datname='$NEWDB'")" = 0 ] || { echo "la base ya existe: no se sobrescribe"; exit 3; }
psqlc -d postgres -c "CREATE DATABASE $NEWDB OWNER kardex_app TEMPLATE template0 ENCODING 'UTF8'"
"${PG_RESTORE:-pg_restore}" ${PGHOST:+-h "$PGHOST"} ${PGPORT:+-p "$PGPORT"} -U "${PGUSER:-postgres}" -d "$NEWDB" --exit-on-error "$W/content/db.dump"
if [ -n "$STG" ]; then "${PYTHON:-python3}" "$HELPER" "$W/content/storage.tar" "$STG"; fi
echo "RESTORE_OK $NEWDB  (verifique y luego cambie DATABASE_URL de forma controlada)"
