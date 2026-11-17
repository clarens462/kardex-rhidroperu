#!/usr/bin/env bash
# Inicia (o reinicia tras un apagado) la DEMO. El túnel solo se levanta si existe secrets/cloudflared.env.
. "$(dirname "$0")/comun.sh"
exigir_docker
# shellcheck disable=SC2046
"${DC[@]}" $(con_tunel) up -d
esperar_sano db && esperar_sano api && esperar_sano web
msg "DEMO iniciada. Los contenedores se reinician solos (restart: unless-stopped) y al arrancar el servidor si Docker está habilitado."
