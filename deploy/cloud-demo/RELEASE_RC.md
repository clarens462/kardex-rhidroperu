# Kardex V10 Cloud DEMO — Release candidata para Contabo (Ubuntu 24.04, Docker Compose)

## 1. Identificación

| | |
|---|---|
| Rama | `release/v10-cloud-demo-rc` (worktree `D:\KardexCloudRelease`), sin push ni merge |
| Base | `99b6bbb` organizaciones autónomas ← `0ae8976` Cloud DEMO ← `2e5296c` OWNER |
| Incorporado | `f12dd23` = cherry-pick de `43cf7e6` (M→MTR, re-sellado de `gre5c/data/MANIFEST.json`) + cierre de pendientes de la release |
| Equivalencias SUNAT | UND→NIU, KG→KGM, PAR→PR, BLS→BG, M3→MTQ, **M→MTR** (todas conservadas) |
| Migración nueva | `f3a4b5c6d7e8` aditiva: `usuarios.clave_temporal_vence` (NULL); sin permisos nuevos (catálogo 142) |
| Ramas de origen | sin cambios: `feat/v10-cloud-demo` 0ae8976, `feat/v10-org-autonomas` 99b6bbb, `fix/v10-gre-unidad-m-mtr` 43cf7e6 |
| OWNER | sin cambios: `deploy/owner-v10-gre` 2e5296c, árbol limpio |

## 2. Cambios de esta release (sobre las ramas de origen)

1. **Restauración y permisos de workers GRE**: `pg_restore` no recupera `CONNECT` de la base ni los roles. Nueva etapa
   `init permisos [--base B] [--solo-roles]` que recrea `kardex_app`, los grupos GRE y un login por empresa con las contraseñas de
   `./secrets` y `gre-workers`, vuelve a conceder `CONNECT` y comprueba con un ingreso real cada worker y su ámbito.
   `restaurar.sh` la usa en `--prueba` y `--reemplazar` (ahora también en una máquina sin base) y verifica que `./secrets` sea el del
   respaldo. `recuperar_maquina_nueva.sh` para un VPS nuevo.
2. **Contraseñas temporales**: vencen (24 h; operador 72 h), abren **una sola sesión** (el primer ingreso la consume y cierra otras),
   cambio obligatorio, invalidación de sesiones. El operador puede emitir una nueva al ADMIN de un cliente
   (`provisionar_organizacion.py restablecer` / `init clave-admin`), nunca a otra organización ni a un no-ADMIN.
3. **`/api/estado`** sin `usuario_bd` ni texto de errores (503 genérico). `/docs`, `/redoc`, `/openapi.json` ocultos en la DEMO.
4. **Límite por IP** del inicio de sesión (20 fallos / 60 intentos en 15 min) además del bloqueo por cuenta; IP desde
   `Cf-Connecting-Ip` vía Caddy (`trusted_proxies_strict`, cabecera sobrescrita). Regla del borde preparada (no aplicada).
5. **CORS** configurable (`KARDEX_CORS_ORIGENES=""` en la DEMO: ninguno).
6. **Respaldo externo cifrado** (`respaldo_externo.sh`, age con clave pública; `rclone` opcional) y huellas de secretos en el respaldo.
7. Documentos: `SEGURIDAD_INTERNET.md`, `RESPALDO_Y_RECUPERACION.md`, este archivo.

## 3. Paquete

```
kardex-v10-cloud-demo-rc-<commit>.tar          (transferir por SSH)
├── kardex-v10-cloud-demo-rc.bundle            git bundle de la rama (clonable; incluye el historial)
├── kardex-xsd-sunat-bundle.tar.gz             XSD/XSL públicos de SUNAT verificados contra MANIFEST.json (sin secretos)
├── RELEASE_RC.md · SEGURIDAD_INTERNET.md · RESPALDO_Y_RECUPERACION.md
└── SHA256SUMS
```

## 4. Instalación reproducible en Ubuntu 24.04 (Contabo)

```bash
# 4.1 Desde tu PC
scp kardex-v10-cloud-demo-rc-<commit>.tar kardex-v10-cloud-demo-rc-<commit>.tar.sha256 root@<vps>:/root/
ssh root@<vps>

# 4.2 Sistema base (como root)
cd /root && sha256sum -c kardex-v10-cloud-demo-rc-<commit>.tar.sha256
apt-get update && apt-get -y upgrade
apt-get install -y ca-certificates curl git openssl age ufw
ufw default deny incoming && ufw default allow outgoing && ufw allow OpenSSH && ufw --force enable
# SSH solo con llave: en /etc/ssh/sshd_config.d/10-kardex.conf -> PasswordAuthentication no ; systemctl reload ssh
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc && chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" > /etc/apt/sources.list.d/docker.list
apt-get update && apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker
docker version && docker compose version            # Compose >= 2.24

# 4.3 Paquete
mkdir -p /root/kardex-rc && tar -xf kardex-v10-cloud-demo-rc-<commit>.tar -C /root/kardex-rc && cd /root/kardex-rc/kardex-v10-cloud-demo-rc-<commit>
sha256sum -c SHA256SUMS
git clone --branch release/v10-cloud-demo-rc kardex-v10-cloud-demo-rc.bundle /opt/kardex-demo
git -C /opt/kardex-demo checkout --detach <commit-completo> && git -C /opt/kardex-demo log -1 --oneline
mkdir -p /opt/kardex-bundle && tar -xzf kardex-xsd-sunat-bundle.tar.gz -C /opt/kardex-bundle
(cd /opt/kardex-bundle && python3 -c "import hashlib,json;m=json.load(open('MANIFEST.json'));b=[f for f,h in m['archivos'].items() if hashlib.sha256(open(f,'rb').read()).hexdigest()!=h];print('XSD_OK' if not b else b)")

# 4.4 Docker Build y Compose
cd /opt/kardex-demo/deploy/cloud-demo
printf 'KARDEX_DEMO_VERSION=%s\n' "$(git -C ../.. rev-parse --short HEAD)" > .env
docker compose config --quiet                          # valida compose.yaml
docker compose build                                   # DOCKER_BUILD (imágenes fijadas por digest)
scripts/instalar.sh --bundle /opt/kardex-bundle        # secretos, db, init base, api+web, siembra, init gre, estado.sh
docker compose ps && scripts/estado.sh                 # ESTADO: PASS
```

## 5. Plan de prueba inicial sin DNS público

Nada se publica: túnel SSH desde tu PC `ssh -L 8080:127.0.0.1:8080 root@<vps>` y abrir http://127.0.0.1:8080.

| # | Prueba | Esperado |
|---|---|---|
| 1 | `scripts/estado.sh` | PASS: contenedores sanos, web 200, API 401 sin token, migración `f3a4b5c6d7e8`, GRE DEMO, API sin salida, sin puertos públicos |
| 2 | `curl -s 127.0.0.1:8080/api/estado` · `curl -s -o /dev/null -w '%{http_code}' 127.0.0.1:8080/docs` | `{"estado":"ok","base_datos":"conectada"}` · 404 |
| 3 | Ingreso `admin.demo` (clave en `secrets/admin_demo`) | entra; rótulo DEMO visible |
| 4 | Alta del cliente B: `scripts/alta_organizacion.sh /root/cliente-b.json` | organización creada; worker GRE de B creado |
| 5 | `admin.b` con su clave temporal → cambio obligatorio; segundo ingreso con la temporal | cambio OK; segundo ingreso 401 «venció o ya fue usada» |
| 6 | admin B crea un operador GRE, le delega GRE; intenta delegar `usuarios.crear` | delegación OK; escalada 422/403 |
| 7 | Restablecer contraseña de un usuario; su sesión abierta | sesión cerrada (401); temporal de un solo uso |
| 8 | Aislamiento: admin A abre por URL un usuario/obra/GRE de B | 403/404; listas sin datos de B |
| 9 | Inventario, compra con proveedor, entrega con GRE DEMO en A y en B | XML firmado sintético, ticket y CDR `SIMULADO-*`; series de cada empresa |
| 10 | Unidad `M` en una GRE | `unitCode="MTR"` en el XML |
| 11 | 21 ingresos fallidos contra cuentas distintas desde la misma IP | 429 desde el 21.º, aun con clave correcta; otra IP no afectada |
| 12 | `scripts/respaldar.sh` y `scripts/restaurar.sh --prueba <DIR>` | `PRUEBA_DE_RESTAURACION: PASS` con `PERMISOS_DE_WORKERS_OK` |
| 13 | `scripts/respaldo_externo.sh --destinatario /root/kardex-respaldo.pub` | `.tar.age` + `.sha256`; descifrable solo con la clave del custodio |
| 14 | `reboot` del VPS | todo vuelve sano solo; `scripts/estado.sh` PASS |
| 15 | `ss -tlnp` en el VPS y `nmap -Pn <ip-vps>` desde fuera | solo SSH expuesto; `127.0.0.1:8080` local; 5432/8020 inexistentes hacia fuera |

## 6. Restauración

[RESPALDO_Y_RECUPERACION.md](RESPALDO_Y_RECUPERACION.md): `restaurar.sh --prueba`, `--reemplazar --confirmo` y recuperación completa
en máquina nueva desde el respaldo externo cifrado.

## 7. Resultados de pruebas (equipo Windows, sin Docker)

Evidencia en `D:\KardexGreE2E\evidencia\rc-0*` (recibos sin secretos; cada clúster desechable se detuvo, se verificó detenido y se borró).

| Prueba | Resultado | Evidencia |
|---|---|---|
| Organizaciones autónomas con la app completa y tokens reales (login, admins A/B, altas, roles, delegación sin escalada, restablecimiento, bloqueo, sesiones, aislamiento A↛B, suspensión) + nuevas: clave temporal que vence y es de un solo uso, operador restablece al ADMIN, `/api/estado` sin detalles, límite por IP, altas privilegiadas cruzadas | **14/14 PASS** | rc-01 |
| GRE E2E V10 (XML, firma sintética, ticket, CDR, sin envíos oficiales) | **16/16 PASS** | rc-02-regresion-gre |
| Unidades SUNAT E2E (incluida **M→MTR**) | **3/3 PASS** | rc-02-gre_e2e_unidades_v10 |
| Alta SUNAT GRE por empresa (custodia DEMO, series, verificación) | **12/12 PASS** | rc-02-gre_configuracion_empresas |
| GRE unitarias (catálogos, equivalencias, CDR, worker, custodia DEMO, workers DEMO) | **272 PASS**, 61 omitidas (necesitan clúster; cubiertas arriba) | rc-03 |
| Ensayo navegador: init + migración `f3a4b5c6d7e8`, siembra 96/96, recorrido 8/8, alta SUNAT 2 empresas 37/37, **GRE DEMO empresa A 16/16 y empresa B 16/16**, 0 envíos oficiales, alta de la organización B por el operador (clave 72 h), worker de B, organizaciones fase 1 en navegador **37/37** | PASS | rc-04 |
| Ensayo navegador, resto: GRE del operador de la organización B, ataques de A sobre B en navegador (fase 2), reinicio y §9–10 | **NO EJECUTADO**: el host se quedó sin memoria y el proceso se detuvo tras la fase 1 (limpieza hecha a mano y verificada). Cubierto a nivel API por rc-01 y por rc-06; repetir en el VPS (§5) | rc-04 |
| Restauración: base temporal, conteos, **control: sin `init permisos` los workers dan SIN_CONNECT**, con `init permisos` entran con su ámbito; **máquina nueva**: clúster nuevo, solo volcado + datos + secretos, roles, base, control, permisos, `kardex_app` entra en `f3a4b5c6d7e8` | **15/15 PASS** | rc-06 |
| Frontend `npm ci` + `npm run build` con `VITE_KARDEX_DEMO=1` | PASS (rótulo DEMO presente) | — |
| Sintaxis de los scripts (`bash -n`) | PASS | — |
| Compuerta de autorización v6 (`--static-only --negative-controls`) | FAIL `OFFICIAL_SUCCESSOR_SOURCE_CHANGED: gre5e/outbox_pg.py`, **idéntico en OWNER 2e5296c**; la release no toca ese archivo (preexistente) | — |

**Pendiente de Linux (no se puede ejecutar aquí):** `docker compose config/build`, imágenes por digest, Caddy 2.11 con
`trusted_proxies_strict` y `header_up`, `instalar.sh`, `estado.sh`, `respaldar.sh`/`restaurar.sh`/`respaldo_externo.sh`/
`recuperar_maquina_nueva.sh` con Docker y `age`, límite por IP con IP real detrás de Caddy, reinicio del VPS, y el resto del ensayo
de navegador (GRE de la organización B, ataques de A sobre B, GRE tras recuperar).

## 8. Pendientes que solo pueden resolverse en el VPS

1. `docker compose build` y `scripts/instalar.sh` (DOCKER_BUILD).
2. `scripts/estado.sh` PASS: API sin salida a Internet y sin puertos públicos en la red real de Docker.
3. Caddy: confirmar que `/api/*` recibe `X-Kardex-Ip-Cliente` correcto y que el 429 por IP se dispara (plan §5 #11).
4. `restaurar.sh --prueba` y `--reemplazar` con Docker; recuperación en VPS nuevo desde `respaldo_externo.sh` + `age`.
5. Plan §5 completo en navegador (GRE de A y de B, ataques cruzados, unidad M→MTR en XML, reinicio).
6. Con aprobación del propietario: Access → túnel → *Protect with Access* → regla de límite (SEGURIDAD_INTERNET.md §8).

## 9. Indicadores

| Indicador | Valor |
|---|---|
| CLOUD_RELEASE_ASSEMBLED | PASS |
| ORG_ADMINISTRATION | PASS |
| USER_ROLES_PASSWORDS | PASS |
| CROSS_TENANT_ISOLATION | PASS (API; fase de ataques en navegador pendiente en el VPS) |
| GRE_DEMO | PASS (empresas A y B en navegador 32/32, E2E 16/16, unidades 3/3; GRE de la organización B pendiente en el VPS) |
| RESTORE_WORKER_PERMISSIONS | PASS |
| INTERNET_SECURITY_CONFIG | PASS (preparado y documentado; Cloudflare sin modificar) |
| DOCKER_BUILD | NOT_RUN (sin Docker en este equipo) |
| OWNER_UNCHANGED | PASS |
| READY_FOR_VPS_INSTALL | YES |
| READY_FOR_PUBLIC_INVITES | NO (falta Docker en el VPS, §8 y la aprobación de Cloudflare Access/túnel) |
