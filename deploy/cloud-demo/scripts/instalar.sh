#!/usr/bin/env bash
# Instala la DEMO en un VPS: secretos propios, imágenes, base nueva, datos ficticios y material GRE DEMO.
# Uso (como root, desde deploy/cloud-demo):  scripts/instalar.sh --bundle /ruta/al/bundle-xsd-sunat
# Idempotente: no regenera secretos existentes, no reinstala una base instalada y no vuelve a sembrar.
. "$(dirname "$0")/comun.sh"

BUNDLE=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --bundle) BUNDLE="${2:-}"; shift 2 ;;
    *) falla "Argumento desconocido: $1" ;;
  esac
done
[[ $EUID -eq 0 ]] || falla "Ejecutar como root: asigna el dueño de cada secreto al usuario del contenedor que lo usa."
exigir_docker
command -v openssl >/dev/null || falla "Falta openssl."
[[ -n "$BUNDLE" && -f "$BUNDLE/MANIFEST.json" ]] || falla "Indicar --bundle con el paquete XSD público de SUNAT (carpeta con MANIFEST.json)."

msg "1/7 Secretos propios de esta instalación (no se imprimen; los existentes se conservan)"
umask 077
mkdir -p secrets/generados
nuevo() { [[ -s "secrets/$1" ]] || { "${@:2}" > "secrets/$1"; }; }
for s in postgres_superuser kardex_app_db gre_worker_db jwt_secret; do nuevo "$s" openssl rand -hex 32; done
nuevo gre_envoltura openssl rand -base64 32
nuevo admin_demo sh -c 'openssl rand -hex 12'
chown "$UID_DB:$UID_APP" secrets/postgres_superuser && chmod 0440 secrets/postgres_superuser   # db (dueño) e init (grupo)
for s in kardex_app_db gre_worker_db jwt_secret gre_envoltura admin_demo; do chown "$UID_APP:$UID_APP" "secrets/$s"; chmod 0400 "secrets/$s"; done
chown "$UID_APP:$UID_APP" secrets/generados && chmod 0700 secrets/generados
chmod 0700 secrets

msg "2/7 Versión de las imágenes"
if [[ ! -f .env ]]; then
  v="$(git -C ../.. rev-parse --short HEAD 2>/dev/null || true)"; [[ -n "$v" ]] || falla "No se pudo leer el commit: instalar desde un checkout de Git."
  printf 'KARDEX_DEMO_VERSION=%s\n' "$v" > .env
fi
msg "    $(cat .env)"

msg "3/7 Construcción de imágenes (versiones fijadas por digest)"
"${DC[@]}" build

msg "4/7 PostgreSQL y base DEMO nueva (instalador normal de Kardex)"
"${DC[@]}" up -d db && esperar_sano db
"${DC[@]}" run --rm init base

msg "5/7 API y web"
"${DC[@]}" up -d api web && esperar_sano api && esperar_sano web

msg "6/7 Datos ficticios por la API"
"${DC[@]}" run --rm seed

msg "7/7 Material GRE DEMO (bundle XSD verificado, certificados sintéticos por empresa, ámbito del worker)"
"${DC[@]}" run --rm -v "$(realpath "$BUNDLE"):/bundle:ro" init gre --bundle /bundle

scripts/estado.sh
msg "Instalación terminada. Acceso local en el VPS: http://127.0.0.1:${KARDEX_DEMO_PUERTO_LOCAL:-8080} (túnel SSH)."
msg "Usuario admin.demo: contraseña en secrets/admin_demo; demás usuarios en secrets/generados/usuarios_demo.json (solo root)."
msg "El acceso público requiere el túnel y Cloudflare Access (README, sección 5). Nada queda expuesto todavía."
