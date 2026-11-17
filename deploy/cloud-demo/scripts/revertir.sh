#!/usr/bin/env bash
# Vuelve a la versión anterior registrada por actualizar.sh (imágenes conservadas; misma base, sin migraciones de por medio).
. "$(dirname "$0")/comun.sh"
exigir_docker
[[ -s .version_anterior ]] || falla "No hay versión anterior registrada."
V="$(cat .version_anterior)"
docker image inspect "kardex-demo-api:$V" "kardex-demo-web:$V" >/dev/null || falla "Faltan las imágenes de $V."
sed -i "s/^KARDEX_DEMO_VERSION=.*/KARDEX_DEMO_VERSION=$V/" .env
# shellcheck disable=SC2046
"${DC[@]}" $(con_tunel) up -d api web
esperar_sano api && esperar_sano web
msg "Revertido a $V."
