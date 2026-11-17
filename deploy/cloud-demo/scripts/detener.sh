#!/usr/bin/env bash
# Detiene la DEMO sin borrar datos (los volúmenes se conservan).
. "$(dirname "$0")/comun.sh"
exigir_docker
"${DC[@]}" --profile tunel stop
msg "DEMO detenida. Datos intactos en los volúmenes kardex-demo_pgdata, kardex-demo_kardex-data y kardex-demo_kardex-branding."
