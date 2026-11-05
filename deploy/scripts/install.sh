#!/usr/bin/env bash
# Kardex V1 — one client per server. Ubuntu 24.04 LTS, run as root ON THE CLIENT'S SERVER after the owner approves it.
# Usage: install.sh <dominio> <repo_dir_with_this_release>   e.g. install.sh kardex.cliente.pe /opt/kardex/app
# Idempotent for packages/users/dirs; the database step refuses a non-empty DB. PostgreSQL listens only on localhost.
set -euo pipefail
umask 027
DOMAIN=${1:?dominio}; APP=${2:-/opt/kardex/app}; MODE=${3:-production}
case "$MODE" in
  production) [[ "$DOMAIN" =~ ^[a-z0-9.-]+\.[a-z]{2,}$ ]] || { echo "dominio inválido"; exit 2; } ;;
  rehearsal) [ "$DOMAIN" = localhost ] || { echo "el ensayo solo permite localhost"; exit 2; } ;;
  *) echo "modo inválido"; exit 2 ;;
esac
[ "$(id -u)" = 0 ] || { echo "ejecutar como root"; exit 2; }
[ -f "$APP/RELEASE_SHA256SUMS" ] || { echo "falta manifiesto del release revisado"; exit 2; }
( cd "$APP" && sha256sum --status -c RELEASE_SHA256SUMS ) || { echo "integridad del release rechazada"; exit 2; }
if [ "$MODE" = production ]; then
  apt-get update -q
  apt-get install -y -q postgresql python3-venv python3-dev build-essential libpq-dev gnupg ufw caddy openssl
else
  # A disposable Linux VM with preinstalled dependencies and a reviewed wheelhouse.
  # No package downloads, public listeners, ACME or firewall changes during the rehearsal.
  for command in psql python3 gpg caddy openssl systemctl; do
    command -v "$command" >/dev/null || { echo "falta requisito local: $command"; exit 2; }
  done
  : "${KARDEX_WHEELHOUSE:?directorio local con wheels revisados para el ensayo sin red}"
fi
id kardex >/dev/null 2>&1 || useradd --system --home /var/lib/kardex --shell /usr/sbin/nologin kardex
id kardex-gre >/dev/null 2>&1 || useradd --system --home /var/lib/kardex-gre --shell /usr/sbin/nologin kardex-gre
install -d -o kardex -g kardex -m 0750 /var/lib/kardex /var/lib/kardex/storage
install -d -o kardex-gre -g kardex-gre -m 0700 /var/lib/kardex-gre
install -d -o root -g kardex -m 0750 /etc/kardex /etc/kardex/secrets
install -d -o root -g root -m 0700 /var/backups/kardex
# Secrets: generated once, never printed.
[ -s /etc/kardex/secrets/kardex_app_db.txt ] || (umask 077; openssl rand -base64 33 | tr -d '/+=\n' > /etc/kardex/secrets/kardex_app_db.txt)
[ -s /etc/kardex/secrets/jwt.txt ] || (umask 077; openssl rand -hex 64 > /etc/kardex/secrets/jwt.txt)
[ -s /etc/kardex/secrets/postgres_su.txt ] || (umask 077; openssl rand -base64 33 | tr -d '/+=
' > /etc/kardex/secrets/postgres_su.txt)
chmod 0600 /etc/kardex/secrets/postgres_su.txt
# PostgreSQL: localhost only, SCRAM.
PGCONF=$(sudo -u postgres psql -tAc 'SHOW config_file')
grep -q "^listen_addresses = 'localhost'" "$PGCONF" || echo "listen_addresses = 'localhost'" >> "$PGCONF"
grep -q "^password_encryption = scram-sha-256" "$PGCONF" || echo "password_encryption = scram-sha-256" >> "$PGCONF"
systemctl restart postgresql
APPPW=$(cat /etc/kardex/secrets/kardex_app_db.txt)
SUPW=$(cat /etc/kardex/secrets/postgres_su.txt)
sudo -u postgres psql -v ON_ERROR_STOP=1 -q -v pw="$APPPW" -v supw="$SUPW" <<'SQL'
SELECT 'CREATE ROLE kardex_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS' WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='kardex_app')\gexec
ALTER ROLE kardex_app PASSWORD :'pw';
ALTER ROLE postgres PASSWORD :'supw';
SELECT 'CREATE DATABASE kardex OWNER kardex_app ENCODING ''UTF8'' TEMPLATE template0' WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname='kardex')\gexec
SQL
# Application.
python3 -m venv /opt/kardex/venv
grep -v -i '^pywin32' "$APP/backend/requirements.txt" > /tmp/kardex-req.txt
if [ "$MODE" = rehearsal ]; then
  /opt/kardex/venv/bin/pip install -q --no-index --find-links "$KARDEX_WHEELHOUSE" -r /tmp/kardex-req.txt
else
  /opt/kardex/venv/bin/pip install -q -r /tmp/kardex-req.txt
fi
rm -f /tmp/kardex-req.txt
# Frontend is built on the release machine (Node 22+) and shipped as frontend/dist: no Node toolchain on the server.
[ -f "$APP/frontend/dist/index.html" ] || { echo "falta frontend/dist (ejecute build_release.sh)"; exit 2; }
rm -rf /opt/kardex/frontend && cp -r "$APP/frontend/dist" /opt/kardex/frontend && chmod -R a+rX /opt/kardex/frontend
umask 027
cat > /etc/kardex/kardex.env <<ENV
DATABASE_URL=postgresql+psycopg://kardex_app:${APPPW}@127.0.0.1:5432/kardex
JWT_SECRET_KEY=$(cat /etc/kardex/secrets/jwt.txt)
KARDEX_STORAGE_ROOT=/var/lib/kardex/storage
ENV
chown root:kardex /etc/kardex/kardex.env; chmod 0640 /etc/kardex/kardex.env
echo "KARDEX_DOMAIN=$DOMAIN" > /etc/kardex/caddy.env
# Schema (empty DB only) — staged GRE role procedure, single transaction.
# Loopback TCP (the clean-install proof requires a loopback server identity); superuser password only in root-owned files.
(umask 077; echo "127.0.0.1:5432:*:postgres:$SUPW" > /root/.pgpass)
KARDEX_SU_URL="postgresql+psycopg://postgres:${SUPW}@127.0.0.1:5432/kardex" /opt/kardex/venv/bin/python "$APP/deploy/scripts/migrate_install.py" --database kardex
# Services.
cp "$APP"/deploy/systemd/kardex-*.service "$APP"/deploy/systemd/kardex-backup.timer /etc/systemd/system/
if [ "$MODE" = rehearsal ]; then
  install -m 0644 "$APP/deploy/config/Caddyfile.local" /etc/caddy/Caddyfile
else
  install -m 0644 "$APP/deploy/config/Caddyfile" /etc/caddy/Caddyfile
fi
mkdir -p /etc/systemd/system/caddy.service.d; printf '[Service]\nEnvironmentFile=/etc/kardex/caddy.env\n' > /etc/systemd/system/caddy.service.d/kardex.conf
systemctl daemon-reload
systemctl enable --now kardex-backend.service
systemctl restart caddy
systemctl disable kardex-gre-worker.service 2>/dev/null || true   # GRE worker stays OFF until written approval
# Firewall: SSH + HTTP/HTTPS only. PostgreSQL and 8020 are never published.
if [ "$MODE" = production ]; then
  ufw allow OpenSSH; ufw allow 80/tcp; ufw allow 443/tcp; ufw --force enable
fi
if [ "$MODE" = rehearsal ]; then
  echo "INSTALL_LOCAL_ONLY https://localhost:8443 — Linux/UAT/backup/restore aún deben verificarse."
else
  echo "INSTALL_OK https://$DOMAIN — siguiente: crear ADMIN (README_DEPLOY.md §4) y configurar backups (§6)."
fi
