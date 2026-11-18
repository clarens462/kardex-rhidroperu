# Kardex V10 — DEMO en la nube (app.ganvexa.online)

DEMO segura de Kardex V10 para un VPS Linux con Docker Compose. **Datos 100 % ficticios. Las GRE son de DEMO:** se firman con
certificados sintéticos, van a un simulador SUNAT local y **no tienen validez tributaria**. Nada se publica en Internet hasta que
el propietario lo apruebe (sección 5).

Base: `2e5296c` (código servido en OWNER) + rama `feat/v10-cloud-demo`. OWNER, sus datos y sus respaldos no se usan ni se copian.
Release candidata: rama `release/v10-cloud-demo-rc` (Cloud DEMO + organizaciones autónomas + M→MTR). Instalación, pruebas y
pendientes: [RELEASE_RC.md](RELEASE_RC.md); Internet: [SEGURIDAD_INTERNET.md](SEGURIDAD_INTERNET.md); respaldos:
[RESPALDO_Y_RECUPERACION.md](RESPALDO_Y_RECUPERACION.md).

## 1. Compatibilidad con Linux (inventario)

| Tema | Hallazgo | Tratamiento en la DEMO |
|---|---|---|
| Frontend | React 19 + Vite 8 + TypeScript 6 (rolldown, lightningcss nativos; el lockfile ya trae los binarios linux-x64-gnu) | Imagen `node:24.20.0-trixie-slim` compila con `VITE_KARDEX_DEMO=1`; Caddy sirve los estáticos |
| Backend | FastAPI 0.141 + Uvicorn + SQLAlchemy 2 + psycopg 3, Python 3.14.7 | `python:3.14.7-slim-trixie`; 46 paquetes con rueda `manylinux` cp314 verificada (`docker/requirements-linux.lock`, versiones exactas de OWNER) |
| PostgreSQL | 18.6, roles GRE separados (`ROLES_PRESTEP.sql`), RLS, revisión GRE oficial solo superusuario | `postgres:18.6-trixie`, SCRAM local y de red; instalación nueva con el instalador normal de Kardex |
| Worker GRE / simulador | En DEMO el worker y el simulador SUNAT corren **dentro de la API** (TLS loopback); el servicio worker aparte es solo para producción | Un único proceso uvicorn (`--workers 1`) para no duplicar la PKI ficticia. `gre5e_worker_scope` admite **una empresa por login de worker** (RLS por `current_user`): con un solo login la segunda empresa no podía simular su GRE. `init gre` crea un login propio por empresa (`gre_demo_w_<org>_<empresa>`, sin SUPERUSER/BYPASSRLS) y `demo.py` lo elige con `KARDEX_GRE_DEMO_WORKERS` (solo en DEMO; sin esa variable, como siempre) |
| Tareas programadas | Ninguna en DEMO (el timer de respaldos de `deploy/systemd` es de producción) | `scripts/respaldar.sh` (programable con cron) |
| Dependencias de Windows | `pywin32` (marcador `win32`), DPAPI y ACL de Windows en `gre5e/custodia_clave_dpapi.py` | `pywin32` no se instala. Ver fila siguiente |
| DPAPI / KXBK2 | El alta SUNAT por empresa guarda credenciales en la custodia KXBK2 v2 cuya clave maestra protege DPAPI: **en Linux fallaba con `DPAPI_NO_DISPONIBLE`** | Nuevo `gre5e/custodia_clave_demo.py`: envoltura AES-256-GCM con un secreto propio de la instalación, **solo** con `KARDEX_GRE_MODO=DEMO` + custodia `ENSAYO`. Producción y OWNER siguen con DPAPI (sin la variable no cambia nada; fuera de DEMO se rechaza) |
| Rutas absolutas | Ninguna ruta de Windows en el código. `backend/.private_uploads` (logos) es fija | Volumen propio `kardex-branding` montado ahí |
| Adjuntos | `KARDEX_STORAGE_ROOT` | Volumen `kardex-data` (`/var/lib/kardex/storage`) |
| Herramientas locales | Los scripts de OWNER (`herramientas/*.py`, DPAPI, rutas `D:/`) no se usan | `init/` porta la instalación y la siembra (contraseñas en archivos 0400/0600) |
| Compilación | Node 24 + npm ci; Python sin compiladores | Dockerfiles multi-etapa, imágenes fijadas por versión **y digest** |
| Red | API 8020, web 8080; la API solo necesita salida hacia SUNAT en producción | Red `interna` **sin salida a Internet** (db, api, web); solo web y cloudflared en `borde` |

## 2. Requisitos del VPS

| | Mínimo | Recomendado |
|---|---|---|
| CPU | 2 vCPU x86-64 | 2 vCPU |
| RAM | 4 GB (la compilación del frontend necesita ~1,5 GB) | 4 GB |
| Disco | 30 GB SSD | 60 GB SSD (respaldos locales) |
| SO | Ubuntu 24.04 LTS o Debian 13 | Ubuntu 24.04 LTS |
| Software | Docker Engine ≥ 26, plugin Docker Compose ≥ 2.24, git, openssl, curl | igual |

Consumo en reposo estimado: ~1 GB de RAM (PostgreSQL ~300 MB, API ~250 MB, Caddy ~30 MB, cloudflared ~30 MB). Límites fijados en
`compose.yaml`: db 1 GB / 1 CPU, api 1 GB / 1,5 CPU, web 256 MB, cloudflared 256 MB. Imágenes ~1,2 GB; datos DEMO < 100 MB.

Instalar Docker (Ubuntu 24.04, como root): https://docs.docker.com/engine/install/ubuntu/ y luego `systemctl enable --now docker`.
Firewall: solo SSH entrante (`ufw allow OpenSSH && ufw enable`). **No** se abren 80/443: el tráfico entra por el túnel saliente.

## 3. Instalación

```bash
git clone <repositorio> /opt/kardex-demo && cd /opt/kardex-demo && git checkout <commit revisado de feat/v10-cloud-demo>
# Copiar al VPS el paquete XSD público de SUNAT verificado (carpeta con MANIFEST.json), p. ej. a /opt/kardex-bundle
cd deploy/cloud-demo
sudo scripts/instalar.sh --bundle /opt/kardex-bundle
```

`instalar.sh` genera los secretos (nunca los imprime), construye las imágenes, crea la base con el instalador normal de Kardex
(`instalar_cliente.py`, migraciones completas hasta la cabeza V10), carga los datos ficticios por la API, prepara el material GRE DEMO
y termina con `scripts/estado.sh`. Es idempotente.

Datos de la DEMO: organización `GANVEXA_DEMO`, empresas ficticias **A** (RUC 20999990003, obras Río Claro y Cerro Azul) y **B**
(RUC 20999990011, obra Puerto Sur), usuarios `admin.demo`, `almacen.demo`, `jefe.demo`, `contabilidad.demo`, `hse.demo`,
`consulta.demo`, `proveedor.demo`. Contraseñas: `secrets/admin_demo` y `secrets/generados/usuarios_demo.json` (solo root).

Comprobación desde tu PC sin publicar nada: `ssh -L 8080:127.0.0.1:8080 root@<vps>` y abrir http://127.0.0.1:8080.

## 4. Uso de la GRE DEMO

1. **Administración → Conexión SUNAT GRE**: elegir la empresa, cargar credenciales **ficticias**, un certificado de prueba cuyo CN
   contenga `SINTETICO` y número de serie = RUC, crear una serie (`T` + 3 caracteres) y «Verificar» (respuesta simulada).
2. **Almacén → Entregas**: obra de la empresa, materiales, «Preparar GRE», transporte privado `ENS100`, confirmar.
3. Reservar número → XML firmado de ensayo → «Simular envío» (ticket) → «Consultar resultado» (CDR sintética) → descargas `SIMULADO-*`.

Bloqueos del lado servidor: `KARDEX_GRE_MODO=DEMO` deshabilita el adaptador SUNAT oficial, la configuración oficial y la custodia de
producción; el firmante DEMO solo acepta certificados autofirmados con `SINTETICO`; la API no tiene ruta de red hacia Internet;
`DESPACHO_REAL_AUTORIZADO` y `MODO_REAL_HABILITABLE` siguen `False` en el código. La web muestra un rótulo permanente
«DEMO · datos ficticios · las GRE no se envían a SUNAT y no tienen validez tributaria».

## 4b. Organizaciones clientes y usuarios

**Una organización independiente por cliente.** Cada organización es un tenant aislado en el servidor: usuarios, roles, obras,
productos, stock, documentos, configuración SUNAT, series y GRE propios. Ningún usuario ve ni modifica otra organización.

**Alta de un cliente (solo el operador de la plataforma, en el servidor; no existe ruta web para esto):**

```bash
cp config/organizacion_demo.json /root/cliente-x.json   # editar: código, nombre, RUC y razón social, administrador, almacenes, obras, módulos
sudo scripts/alta_organizacion.sh /root/cliente-x.json  # pide la contraseña temporal del administrador sin mostrarla
```

El script reutiliza el instalador de Kardex (`bootstrap_admin`, matriz de roles aprobada), rechaza códigos, RUC o usuarios ya
usados, vuelve a firmar el recibo de ensayo con todas las organizaciones y prepara el certificado sintético y el login de worker GRE
de la nueva empresa. Suspender o reactivar un cliente (mientras esté suspendido sus usuarios no operan; A no se ve afectado):

```bash
docker compose run --rm init estado --organizacion CLIENTE_X --activa no --motivo "Contrato suspendido"
docker compose run --rm init estado --organizacion CLIENTE_X --activa si --motivo "Reactivación"
```

**El administrador del cliente, desde Administración → Usuarios:**

- crea cuentas personales (una por persona; por defecto deben cambiar la contraseña inicial en su primer ingreso);
- cambia roles (ALMACEN: compras, proveedores, inventarios, entregas y requerimientos; CONTABILIDAD: aprobaciones y pagos;
  CONSULTA: solo lectura; HSE; PROVEEDOR: portal) y asigna obras;
- concede o retira permisos adicionales por usuario: GRE (consultar / preparar), transporte, maestro de almacenes y unidades;
  solo los que él mismo tiene;
- restablece contraseñas (clave temporal mostrada una sola vez, cambio obligatorio, sesiones cerradas) y desactiva cuentas.

Una contraseña temporal (alta o restablecimiento) **vence a las 24 h** (`KARDEX_CLAVE_TEMPORAL_HORAS`) y **abre una sola sesión**:
el primer ingreso la consume y esa sesión solo sirve para cambiarla; si se pierde antes, el administrador la restablece de nuevo.
Si el único administrador de un cliente pierde su acceso, el operador de la plataforma le emite otra (vence a las 72 h):

```bash
T="$(mktemp -d)"; chmod 0700 "$T"; read -r -s -p "Clave temporal: " C; printf '%s' "$C" > "$T/clave"; unset C; chown -R 10001:10001 "$T"
docker compose run --rm -v "$T:/alta" init clave-admin --organizacion CLIENTE_X --usuario admin.x --clave-archivo /alta/clave --motivo "Olvido"; rm -rf "$T"
```

Un ADMIN siempre es completo (mismas capacidades que el primero) y solo otro ADMIN completo puede crearlo o quitárselo; la
organización nunca se queda sin administrador. La configuración SUNAT (credenciales, certificados, series) es exclusiva de ADMIN;
preparar GRE es un permiso aparte. Contraseñas: 8 a 128 caracteres sin el nombre de usuario; 5 intentos fallidos bloquean la
cuenta 15 minutos (el administrador puede restablecerla antes) y, además, 20 fallos o 60 intentos desde una misma IP en 15 minutos
la frenan con 429 (SEGURIDAD_INTERNET.md §5). Cada usuario cambia la suya en «Cambiar contraseña» (barra superior).

Cloudflare Access es una capa adicional: decide quién llega a la página; Kardex decide qué puede hacer cada cuenta.

## 5. Publicación con Cloudflare (NO ejecutado; requiere aprobación)

Procedimiento revisado y lista de verificación: [SEGURIDAD_INTERNET.md](SEGURIDAD_INTERNET.md) (Access antes del túnel, *Protect
with Access* en el conector, límite de solicitudes en el borde). Resumen:

Sin puertos entrantes: `cloudflared` abre un túnel saliente y Cloudflare termina el HTTPS público.

1. **Zero Trust → Networks → Tunnels → Create tunnel** (tipo Cloudflared), nombre `kardex-demo`. Copiar el token y en el VPS:
   `umask 077; printf 'TUNNEL_TOKEN=%s\n' '<token>' > secrets/cloudflared.env` (no va a Git).
2. **Access → Applications → Add → Self-hosted**: dominio `app.ganvexa.online`, sesión 8–24 h. Política **Allow** con
   «Emails» = lista de invitados (o «Emails ending in» de tu dominio). Sin reglas `Bypass` ni `Everyone`. Método: código por correo
   (One-time PIN). **Crear la aplicación de Access antes del paso 3**, para que el host nunca quede abierto.
3. En el túnel, **Public hostname**: `app.ganvexa.online` → `HTTP` → `web:8080`. Este paso crea el registro DNS (CNAME) en
   Cloudflare: es el único cambio de DNS y queda pendiente de aprobación. El sitio comercial en Cloudflare Pages no se toca.
4. `scripts/iniciar.sh` (levanta `cloudflared` porque existe `secrets/cloudflared.env`) y `scripts/estado.sh`.
5. Opcional en Cloudflare: SSL/TLS «Full», «Always Use HTTPS», HSTS en el borde y WAF gestionado.

Cookies, CSRF, CORS: la sesión de Kardex es un token Bearer en el navegador (no cookies), así que no hay superficie CSRF por cookies;
web y `/api` comparten origen (`https://app.ganvexa.online`), por lo que CORS no interviene. Access agrega su propia cookie
`CF_Authorization` (Secure, HttpOnly) en el borde. Caddy envía CSP, HSTS, `X-Frame-Options DENY`, `nosniff` y `noindex`.

## 6. Operación

| Acción | Comando (desde `deploy/cloud-demo`, como root) |
|---|---|
| Iniciar / tras reiniciar el VPS | `scripts/iniciar.sh` (los contenedores tienen `restart: unless-stopped`; con Docker habilitado arrancan solos) |
| Detener (conserva datos) | `scripts/detener.sh` |
| Salud | `scripts/estado.sh` (contenedores, web 200, API 401, base, modo DEMO, **salida a Internet de la API bloqueada**, sin puertos públicos) |
| Respaldo | `scripts/respaldar.sh [/destino]` (pg_dump + datos + conteos + huellas de secretos + SHA-256) |
| Respaldo externo cifrado | `scripts/respaldo_externo.sh --destinatario /root/kardex-respaldo.pub` (age; incluye `./secrets`; RESPALDO_Y_RECUPERACION.md) |
| Prueba de restauración | `scripts/restaurar.sh --prueba DIR` (base nueva temporal, conteos, migración y ingreso real de cada worker GRE; la borra) |
| Recuperación | `scripts/restaurar.sh --reemplazar DIR --confirmo` (respalda antes, conserva la base actual renombrada y rehace roles y `CONNECT` de los workers) |
| Recuperación en máquina nueva | `scripts/recuperar_maquina_nueva.sh DIR_DESCIFRADO --confirmo` |
| Actualizar | `git checkout <commit>` y `scripts/actualizar.sh` (respalda; se niega si hay migraciones; vuelve sola si no queda sana) |
| Revertir | `scripts/revertir.sh` |
| Logs | `docker compose logs --tail 200 api` (rotación 5×20 MB; los secretos nunca se registran: van en archivos, no en variables de Compose) |

Los secretos **no** van en los respaldos locales (solo sus huellas): viajan únicamente en el respaldo externo cifrado (sin
`gre_envoltura` la custodia DEMO no se abre; sin `jwt_secret` el recibo de ensayo deja de ser válido).

## 7. Seguridad aplicada

- Contenedores con `no-new-privileges`, `cap_drop: ALL` (db solo con las capacidades del entrypoint oficial), raíz de solo lectura
  (api, web, cloudflared, jobs), usuarios sin privilegios (api 10001, web 10002, cloudflared nonroot), límites de CPU y memoria.
- PostgreSQL sin puertos publicados, solo en la red interna, SCRAM; roles de Kardex sin SUPERUSER/BYPASSRLS; un login de worker GRE por empresa, cada uno limitado por RLS a la suya.
- Secretos en `./secrets` (0400/0440, dueño = uid del contenedor), montados como Docker secrets; ninguno en Git, imágenes ni logs.
- Sin datos ni credenciales de OWNER; sin archivos DPAPI; certificados y credenciales SUNAT solo ficticios.

## 8. Ensayo realizado sin Docker

En el equipo de desarrollo no hay Docker ni WSL: `ensayo/ensayo_windows.py` ejecuta los mismos `init/`, siembra y salud contra un
PostgreSQL 18.6 desechable, la API con el entorno de `compose.yaml` y la web DEMO, con E2E del navegador (`e2e/`), reinicio y
restauración. Las imágenes y `compose.yaml` deben comprobarse en Linux (`docker compose build` + `scripts/instalar.sh`) antes de publicar.
