#!/usr/bin/env bash
# Copia externa CIFRADA de la DEMO para un almacenamiento independiente del VPS (RESPALDO_Y_RECUPERACION.md).
#   scripts/respaldo_externo.sh --destinatario /root/kardex-respaldo.pub [--respaldo DIR] [--salida /var/backups/kardex-demo-externo]
# Empaqueta un respaldo de respaldar.sh (uno nuevo si no se indica DIR) MÁS ./secrets y .env, y lo cifra con age para la clave
# PÚBLICA indicada: en el VPS no queda nada que permita descifrarlo (la clave privada vive fuera, con su custodio).
# Deja <nombre>.tar.age y <nombre>.tar.age.sha256 en la salida. Para enviarlo fuera, opcional: KARDEX_RESPALDO_RCLONE=remoto:ruta
# (rclone ya configurado por el operador con cualquier almacenamiento compatible: S3, B2, SFTP...). Sin esa variable no se envía nada.
. "$(dirname "$0")/comun.sh"
PUB=""; DIR=""; SALIDA="/var/backups/kardex-demo-externo"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --destinatario) PUB="${2:-}"; shift 2 ;;
    --respaldo) DIR="${2:-}"; shift 2 ;;
    --salida) SALIDA="${2:-}"; shift 2 ;;
    *) falla "Argumento desconocido: $1" ;;
  esac
done
[[ $EUID -eq 0 ]] || falla "Ejecutar como root (lee ./secrets)."
command -v age >/dev/null || falla "Falta age: apt-get install -y age"
[[ -f "$PUB" ]] && grep -qE '^age1[0-9a-z]{58}$' "$PUB" || falla "--destinatario debe ser un archivo con UNA clave pública age (age1...), nunca la privada."
grep -q 'AGE-SECRET-KEY' "$PUB" && falla "El archivo indicado contiene una clave PRIVADA: no debe estar en el VPS."
if [[ -z "$DIR" ]]; then
  scripts/respaldar.sh >/dev/null
  DIR="$(ls -1dt /var/backups/kardex-demo/kardex-demo-* | head -n 1)"
fi
DIR="$(realpath "$DIR")"
(cd "$DIR" && sha256sum -c --quiet SHA256SUMS) || falla "Respaldo $DIR alterado o incompleto."
umask 077; mkdir -p "$SALIDA"
N="kardex-demo-externo-$(basename "$DIR" | sed 's/^kardex-demo-//')"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
mkdir "$T/$N"; cp -a "$DIR" "$T/$N/respaldo"; cp -a secrets "$T/$N/secrets"; cp .env "$T/$N/env"
rm -f "$T/$N/secrets/cloudflared.env"   # el token del túnel se emite de nuevo en Cloudflare: no viaja en el respaldo
git -C ../.. rev-parse HEAD > "$T/$N/commit.txt" 2>/dev/null || true
(cd "$T/$N" && find . -type f ! -name CONTENIDO.sha256 -print0 | sort -z | xargs -0 sha256sum > CONTENIDO.sha256)
tar -C "$T" -cf - "$N" | age -R "$PUB" -o "$SALIDA/$N.tar.age"
(cd "$SALIDA" && sha256sum "$N.tar.age" > "$N.tar.age.sha256")
msg "Respaldo externo cifrado: $SALIDA/$N.tar.age ($(du -h "$SALIDA/$N.tar.age" | cut -f1)); SHA-256 en $N.tar.age.sha256"
if [[ -n "${KARDEX_RESPALDO_RCLONE:-}" ]]; then
  command -v rclone >/dev/null || falla "KARDEX_RESPALDO_RCLONE definido pero falta rclone."
  rclone copy "$SALIDA/$N.tar.age" "$KARDEX_RESPALDO_RCLONE" && rclone copy "$SALIDA/$N.tar.age.sha256" "$KARDEX_RESPALDO_RCLONE"
  msg "Copiado a $KARDEX_RESPALDO_RCLONE"
else
  msg "No se envió a ningún almacenamiento (KARDEX_RESPALDO_RCLONE vacío). Copiarlo fuera del VPS (scp/rclone)."
fi
