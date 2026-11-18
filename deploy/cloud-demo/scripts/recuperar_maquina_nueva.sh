#!/usr/bin/env bash
# Recuperación completa en una máquina NUEVA desde un respaldo externo ya descifrado (RESPALDO_Y_RECUPERACION.md §4).
#   scripts/recuperar_maquina_nueva.sh /root/recuperacion/kardex-demo-externo-AAAAMMDD-HHMMSS --confirmo
# Requiere un checkout del mismo commit (commit.txt del paquete) y que esta instalación aún no tenga secretos ni base.
# Pone ./secrets y .env del paquete con los dueños de instalar.sh, construye las imágenes y llama a restaurar.sh --reemplazar.
. "$(dirname "$0")/comun.sh"
P="${1:-}"; CONF="${2:-}"
[[ $EUID -eq 0 ]] || falla "Ejecutar como root."
[[ -d "$P/respaldo" && -d "$P/secrets" && -f "$P/env" && "$CONF" == --confirmo ]] || falla "Uso: recuperar_maquina_nueva.sh DIR_DESCIFRADO --confirmo"
exigir_docker
P="$(realpath "$P")"
(cd "$P" && sha256sum -c --quiet CONTENIDO.sha256) || falla "Paquete alterado o incompleto (CONTENIDO.sha256)."
[[ ! -e secrets/jwt_secret ]] || falla "Esta instalación ya tiene secretos: usar scripts/restaurar.sh --reemplazar (no se sobrescriben)."
if [[ -f "$P/commit.txt" ]]; then
  [[ "$(git -C ../.. rev-parse HEAD)" == "$(cat "$P/commit.txt")" ]] || falla "El checkout no es el commit del respaldo: git checkout $(cat "$P/commit.txt")"
fi
msg "1/3 Secretos y versión del respaldo"
umask 077; mkdir -p secrets/generados
cp -a "$P/secrets/." secrets/; cp "$P/env" .env
chown "$UID_DB:$UID_APP" secrets/postgres_superuser && chmod 0440 secrets/postgres_superuser
for s in kardex_app_db gre_worker_db jwt_secret gre_envoltura admin_demo; do chown "$UID_APP:$UID_APP" "secrets/$s"; chmod 0400 "secrets/$s"; done
chown -R "$UID_APP:$UID_APP" secrets/generados && chmod 0700 secrets/generados secrets
msg "2/3 Imágenes de la versión $(sed -n 's/^KARDEX_DEMO_VERSION=//p' .env)"
"${DC[@]}" build
msg "3/3 Restauración (datos, roles, base, permisos de los workers GRE)"
scripts/restaurar.sh --reemplazar "$P/respaldo" --confirmo
scripts/estado.sh
msg "Recuperada. El túnel no se levanta hasta crear de nuevo secrets/cloudflared.env (SEGURIDAD_INTERNET.md)."
