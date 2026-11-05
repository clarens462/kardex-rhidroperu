#!/usr/bin/env bash
# Encrypted Kardex backup: DB (custom format, read-only session) + private storage, encrypted to the CLIENT's public
# key (the private key stays OFF the server). Keeps 14 daily copies; copy them off-site (see README_DEPLOY.md).
set -euo pipefail
umask 077
DB=${KARDEX_DB:-kardex}; OUT=${KARDEX_BACKUP_DIR:-/var/backups/kardex}; STORAGE=${KARDEX_STORAGE_ROOT:-/var/lib/kardex/storage}
RCPT=${KARDEX_BACKUP_RECIPIENT:?set KARDEX_BACKUP_RECIPIENT (gpg key id/fingerprint of the client backup key)}
export PGHOST=${PGHOST:-127.0.0.1}   # uses /root/.pgpass written by install.sh
TS=$(date -u +%Y%m%dT%H%M%SZ); W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
mkdir -p "$OUT"
PGOPTIONS="-c default_transaction_read_only=on" "${PG_DUMP:-pg_dump}" ${PGHOST:+-h "$PGHOST"} ${PGPORT:+-p "$PGPORT"} -U "${PGUSER:-postgres}" -d "$DB" -Fc -f "$W/db.dump"
"${PG_RESTORE:-pg_restore}" -l "$W/db.dump" > /dev/null   # dump must be readable before it counts
tar -C "$(dirname "$STORAGE")" -cf "$W/storage.tar" "$(basename "$STORAGE")"
( cd "$W" && sha256sum db.dump storage.tar > SHA256SUMS && tar -cf bundle.tar db.dump storage.tar SHA256SUMS )
gpg --batch --yes --trust-model always -r "$RCPT" -o "$OUT/kardex-$TS.tar.gpg" -e "$W/bundle.tar"
sha256sum "$OUT/kardex-$TS.tar.gpg" > "$OUT/kardex-$TS.tar.gpg.sha256"
ls -1t "$OUT"/kardex-*.tar.gpg 2>/dev/null | tail -n +15 | while read -r f; do rm -f "$f" "$f.sha256"; done
echo "BACKUP_OK $OUT/kardex-$TS.tar.gpg"
