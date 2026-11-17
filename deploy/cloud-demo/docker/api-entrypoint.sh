#!/bin/sh
# Arma la conexión, el worker GRE y la firma JWT desde los secretos montados (nunca desde variables de Compose ni argumentos).
set -eu
S="${KARDEX_DEMO_SECRETS:-/run/secrets}"
H="${KARDEX_DEMO_PG_HOST:-db}"; P="${KARDEX_DEMO_PG_PORT:-5432}"; D="${KARDEX_DEMO_DB:-kardex_demo}"
leer() { tr -d '\r\n' < "$S/$1"; }
DATABASE_URL="postgresql+psycopg://kardex_app:$(leer kardex_app_db)@$H:$P/$D"
KARDEX_GRE_WORKER_URL="postgresql+psycopg://gre_official_worker:$(leer gre_worker_db)@$H:$P/$D"
JWT_SECRET_KEY="$(leer jwt_secret)"
export DATABASE_URL KARDEX_GRE_WORKER_URL JWT_SECRET_KEY
exec "$@"
