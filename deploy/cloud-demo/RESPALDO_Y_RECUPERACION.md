# Kardex V10 Cloud DEMO — Respaldo y recuperación

Comandos desde `deploy/cloud-demo`, como root. No se contrató ni configuró ningún almacenamiento de pago: el respaldo externo queda
listo para cualquier destino que `rclone` admita (S3 compatible, Backblaze B2, SFTP en otro proveedor, etc.).

## 1. Qué se respalda

| Elemento | Dónde vive | Cómo se respalda | Sin él… |
|---|---|---|---|
| Base `kardex_demo` | volumen `pgdata` | `pg_dump -Fc` consistente sin detener (`db.dump`) + `globales.sql` (roles, sin contraseñas) | se pierde todo |
| Adjuntos | `kardex-data:/var/lib/kardex/storage` | `datos.tar.gz` | documentos y evidencias |
| Custodia GRE DEMO (credenciales ficticias envueltas) | `kardex-data:/var/lib/kardex/gre-custodia` | `datos.tar.gz` | hay que repetir el alta SUNAT DEMO |
| Material GRE (bundle XSD, certificados sintéticos) | `kardex-data:/var/lib/kardex/gre-material` | `datos.tar.gz` | `init gre` de nuevo |
| Simulador SUNAT DEMO (PKI ficticia) | `kardex-data:/var/lib/kardex/gre-demo` | `datos.tar.gz` | CDR anteriores no verificables |
| **Logins de worker GRE por empresa** | `kardex-data:/var/lib/kardex/gre-workers` (`workers.json` + `*.clave`) | `datos.tar.gz` | la GRE DEMO no procesa tras restaurar |
| Recibo de ensayo firmado | `kardex-data:/var/lib/kardex/recibo_ensayo.json` | `datos.tar.gz` | la instancia deja de ser «de ensayo» |
| Logos de la organización | `kardex-branding` | `branding.tar.gz` | logos |
| Secretos | `./secrets` (6 archivos + `generados/`) | **solo** en el respaldo externo cifrado (§3); el local guarda sus huellas SHA-256 | sin `gre_envoltura` no abre la custodia; sin `jwt_secret` el recibo no valida |
| Versión | `.env` + commit | `version.env` y `commit.txt` | se reconstruye otra versión |
| Token del túnel | `secrets/cloudflared.env` | **no** se respalda: se emite de nuevo en Cloudflare | — |

Las imágenes Docker no se respaldan: se reconstruyen desde el commit (versiones fijadas por digest).

## 2. Respaldo local (en el VPS)

```bash
scripts/respaldar.sh                       # /var/backups/kardex-demo/kardex-demo-AAAAMMDD-HHMMSS (0700), con SHA256SUMS
scripts/restaurar.sh --prueba <DIR>        # base temporal: conteos, migración y permisos de cada worker GRE; la borra
```

## 3. Respaldo externo cifrado

**Cifrado:** `age` (X25519 + ChaCha20-Poly1305) hacia una **clave pública**. El VPS solo tiene la pública: quien tome el VPS no puede
descifrar los respaldos, y el respaldo no sirve a quien tome el almacenamiento.

**Custodia de la clave** (una sola vez, en el equipo del propietario, nunca en el VPS):

```bash
age-keygen -o kardex-respaldo.key           # imprime "Public key: age1..."
# 1) kardex-respaldo.key (privada): gestor de contraseñas del propietario + copia en USB cifrado guardada aparte. Dos custodios.
# 2) La línea pública age1... va al VPS:
ssh root@<vps> 'umask 077; cat > /root/kardex-respaldo.pub' <<< 'age1...'
```

Rotación: anual o si un custodio deja el proyecto (nueva pareja; los respaldos viejos siguen con la clave vieja hasta vencer).

**Generar y enviar:**

```bash
apt-get install -y age                                     # rclone solo si se envía a un almacenamiento
scripts/respaldo_externo.sh --destinatario /root/kardex-respaldo.pub
# -> /var/backups/kardex-demo-externo/kardex-demo-externo-AAAAMMDD-HHMMSS.tar.age (+ .sha256)
# Envío opcional, cuando exista el almacenamiento independiente (rclone config ya hecho por el operador):
KARDEX_RESPALDO_RCLONE=remoto:kardex-demo scripts/respaldo_externo.sh --destinatario /root/kardex-respaldo.pub
```

El paquete contiene: el respaldo completo de `respaldar.sh`, `./secrets` (sin `cloudflared.env`), `.env`, `commit.txt` y
`CONTENIDO.sha256`. El script rechaza un archivo que contenga una clave privada.

## 4. Periodicidad recomendada (cron de root)

```cron
15 3 * * *  cd /opt/kardex-demo/deploy/cloud-demo && scripts/respaldo_externo.sh --destinatario /root/kardex-respaldo.pub >> /var/log/kardex-respaldo.log 2>&1
45 3 * * *  find /var/backups/kardex-demo /var/backups/kardex-demo-externo -mindepth 1 -maxdepth 1 -mtime +7 -exec rm -rf {} +
30 4 1 * *  cd /opt/kardex-demo/deploy/cloud-demo && scripts/restaurar.sh --prueba "$(ls -1dt /var/backups/kardex-demo/kardex-demo-* | head -n1)" >> /var/log/kardex-respaldo.log 2>&1
```

Diario (RPO ≤ 24 h), 7 días en el VPS; en el almacenamiento externo 30 diarios + 12 mensuales (regla de ciclo de vida del proveedor).
Prueba de restauración automática mensual; recuperación completa en máquina nueva trimestral (§6).

## 5. Restauración

**En la misma instalación** (respalda primero el estado actual y conserva la base anterior renombrada):

```bash
scripts/restaurar.sh --reemplazar /var/backups/kardex-demo/kardex-demo-AAAAMMDD-HHMMSS --confirmo
```

Orden: datos → `init permisos --solo-roles` (kardex_app, grupos GRE y un login por empresa, con las contraseñas de `./secrets` y de
`gre-workers`) → `pg_restore` en base nueva → conteos y migración → `init permisos` (vuelve a conceder `CONNECT`, que pg_restore no
recupera, y comprueba con un ingreso real que cada worker entra y ve su ámbito) → inicio. Se niega si `./secrets` no es el del
respaldo (huellas de `jwt_secret` y `gre_envoltura`).

**En una máquina nueva** (VPS perdido):

```bash
# En el VPS nuevo: Docker según RELEASE_RC.md §2 y el mismo commit (commit.txt del paquete)
git clone kardex-v10-cloud-demo-rc.bundle /opt/kardex-demo && cd /opt/kardex-demo && git checkout <commit>
apt-get install -y age
# Descifrar SIN dejar la clave privada en el servidor: se lee por la sesión SSH y no toca el disco
mkdir -m 0700 /root/recuperacion
# (desde el equipo del custodio)  cat kardex-respaldo.key | ssh root@<vps-nuevo> 'age -d -i - /root/kardex-demo-externo-X.tar.age | tar -x -C /root/recuperacion'
cd deploy/cloud-demo
scripts/recuperar_maquina_nueva.sh /root/recuperacion/kardex-demo-externo-AAAAMMDD-HHMMSS --confirmo
```

`recuperar_maquina_nueva.sh` verifica `CONTENIDO.sha256` y el commit, coloca `./secrets` y `.env` con los dueños de `instalar.sh`,
construye las imágenes y ejecuta `restaurar.sh --reemplazar`. Luego: emitir un token nuevo del túnel (SEGURIDAD_INTERNET.md §2),
`scripts/iniciar.sh`, `scripts/estado.sh`, y borrar `/root/recuperacion` (`rm -rf`).

## 6. Prueba de recuperación

| Prueba | Dónde | Estado |
|---|---|---|
| `restaurar.sh --prueba` equivalente: base temporal, conteos, migración, workers sin permisos (control) y con `init permisos` | Windows, PostgreSQL 18.6 desechable (`ensayo/ensayo_organizaciones.py` §9b) | ejecutada (ver RELEASE_RC.md) |
| Máquina nueva: clúster nuevo, solo volcado + datos + secretos, roles, base, permisos, API, GRE DEMO de A y B | Windows (`ensayo_organizaciones.py` §10) | ejecutada (ver RELEASE_RC.md) |
| `restaurar.sh`, `respaldo_externo.sh` y `recuperar_maquina_nueva.sh` con Docker real, `age` y descifrado por SSH | VPS Ubuntu 24.04 | **pendiente de Linux** |

Prueba trimestral en Linux: crear un VPS temporal, recuperar el último `.tar.age` con §5, ejecutar `scripts/estado.sh`, ingresar
con un usuario de A y uno de B, consultar una GRE y su CDR, emitir una GRE DEMO nueva por empresa; registrar fecha, commit, tamaño
del respaldo y duración (RTO objetivo: 1 h); destruir el VPS temporal.
