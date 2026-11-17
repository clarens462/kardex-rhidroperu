#!/usr/bin/env bash
# Verificación de salud sin secretos: contenedores, web, API, base, aislamiento de red de la API y modo GRE.
. "$(dirname "$0")/comun.sh"
exigir_docker
fallos=0
ok() { printf '  %-44s %s\n' "$1" "$2"; }
mal() { ok "$1" "FALLA ($2)"; fallos=$((fallos + 1)); }

msg "Contenedores"
"${DC[@]}" --profile tunel ps --format 'table {{.Service}}\t{{.Status}}'
for s in db api web; do
  id="$("${DC[@]}" ps -q "$s")"; e="$([[ -n "$id" ]] && docker inspect -f '{{.State.Health.Status}}' "$id" || echo detenido)"
  [[ "$e" == healthy ]] && ok "$s" sano || mal "$s" "$e"
done

msg "Comprobaciones"
P="${KARDEX_DEMO_PUERTO_LOCAL:-8080}"
c="$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$P/login" || true)"; [[ "$c" == 200 ]] && ok "web /login" 200 || mal "web /login" "$c"
c="$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$P/api/almacenes/operativos" || true)"; [[ "$c" == 401 ]] && ok "api sin credenciales" "401 (esperado)" || mal "api sin credenciales" "$c"
v="$("${DC[@]}" exec -T db sh -c 'PGPASSWORD="$(cat /run/secrets/postgres_superuser)" psql -h 127.0.0.1 -U postgres -d kardex_demo -At -c "SELECT version_num FROM alembic_version"' 2>/dev/null || true)"
[[ -n "$v" ]] && ok "base kardex_demo (migración)" "$v" || mal "base kardex_demo" "sin respuesta"
modo="$("${DC[@]}" exec -T api printenv KARDEX_GRE_MODO 2>/dev/null || true)"; [[ "$modo" == DEMO ]] && ok "GRE" "modo DEMO" || mal "GRE" "modo '$modo'"
salida="$("${DC[@]}" exec -T api python -c '
import socket
for h in ("e-guiaremision.sunat.gob.pe", "api-seguridad.sunat.cloud", "1.1.1.1"):
    try:
        socket.create_connection((h, 443), timeout=4).close(); print("ABIERTA", h); break
    except OSError:
        pass
else:
    print("BLOQUEADA")' 2>/dev/null || true)"
[[ "$salida" == BLOQUEADA ]] && ok "salida a Internet desde la API" "BLOQUEADA (SUNAT inalcanzable)" || mal "salida a Internet desde la API" "$salida"
publicos="$(docker ps --filter "label=com.docker.compose.project=kardex-demo" --format '{{.Ports}}' | tr ',' '\n' | grep -E '0\.0\.0\.0|\[::\]|:::' || true)"
[[ -z "$publicos" ]] && ok "puertos publicados fuera de 127.0.0.1" ninguno || mal "puertos públicos" "$publicos"
[[ $fallos -eq 0 ]] && msg "ESTADO: PASS" || { msg "ESTADO: $fallos FALLAS"; exit 1; }
