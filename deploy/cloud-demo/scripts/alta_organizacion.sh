#!/usr/bin/env bash
# Operador de la plataforma Ganvexa: alta de una organización cliente en la DEMO (no existe ruta web para esto).
# Uso (como root, desde deploy/cloud-demo):  scripts/alta_organizacion.sh /ruta/cliente.json
# El archivo sigue el formato de config/organizacion_demo.json (organización, empresa inicial con RUC y razón social, administrador,
# almacenes, obras, áreas y módulos). La contraseña temporal del administrador se escribe aquí sin eco; el administrador debe
# cambiarla en su primer ingreso. Después se prepara el material GRE DEMO y el login de worker de la nueva empresa.
. "$(dirname "$0")/comun.sh"
CONFIG="${1:-}"
[[ $EUID -eq 0 ]] || falla "Ejecutar como root."
[[ -f "$CONFIG" ]] || falla "Uso: scripts/alta_organizacion.sh /ruta/cliente.json"
exigir_docker
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
chmod 0700 "$T"; cp "$CONFIG" "$T/cliente.json"
read -r -s -p "Contraseña temporal del administrador (8 a 128 caracteres): " C1; echo
read -r -s -p "Repítela: " C2; echo
[[ "$C1" == "$C2" && ${#C1} -ge 8 && ${#C1} -le 128 ]] || falla "Las contraseñas no coinciden o no cumplen la longitud."
printf '%s' "$C1" > "$T/clave"; unset C1 C2
chown -R "$UID_APP:$UID_APP" "$T"
msg "Alta de la organización (el recibo de ensayo se vuelve a firmar con todas las organizaciones)"
"${DC[@]}" run --rm -v "$T:/alta" init organizacion --config /alta/cliente.json --clave-archivo /alta/clave
msg "Material GRE DEMO y login de worker de la nueva empresa"
"${DC[@]}" run --rm init gre   # la API lee el recibo y el mapa de workers en cada solicitud: no hace falta reiniciarla
msg "Organización creada. Entrega al administrador su usuario y la contraseña temporal por un canal seguro."
