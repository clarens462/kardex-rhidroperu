# Funciones comunes de los scripts de operación de la DEMO (se cargan con `. scripts/comun.sh`). Bash, Linux, Docker Compose v2.
set -euo pipefail
DEMO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$DEMO_DIR"
DC=(docker compose --project-directory "$DEMO_DIR" -f "$DEMO_DIR/compose.yaml")
UID_APP=10001; UID_DB=999

msg() { printf '[kardex-demo] %s\n' "$*"; }
falla() { printf '[kardex-demo] ERROR: %s\n' "$*" >&2; exit 1; }

exigir_docker() {
  command -v docker >/dev/null || falla "Docker no está instalado (ver README, sección 2)."
  local v; v="$(docker compose version --short 2>/dev/null)" || falla "Falta el plugin Docker Compose v2."
  local mayor menor; IFS=. read -r mayor menor _ <<<"${v#v}"
  (( mayor > 2 || (mayor == 2 && menor >= 24) )) || falla "Docker Compose $v: se requiere 2.24 o superior."
}

con_tunel() { [[ -f secrets/cloudflared.env ]] && echo "--profile tunel" || true; }

esperar_sano() {   # esperar_sano <servicio> [segundos]
  local s="$1" t="${2:-180}" id estado
  for ((i = 0; i < t; i += 3)); do
    id="$("${DC[@]}" ps -q "$s" 2>/dev/null || true)"
    estado="$([[ -n "$id" ]] && docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$id" 2>/dev/null || echo ausente)"
    [[ "$estado" == healthy ]] && return 0
    sleep 3
  done
  falla "$s no quedó sano en ${t}s (estado: $estado). Revisar: docker compose logs $s"
}
