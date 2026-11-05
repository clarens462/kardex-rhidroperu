# Ensayo Linux + HTTPS en un VPS temporal (procedimiento exacto)

Estado: **PREPARADO, NO EJECUTADO.** Este equipo no dispone de Linux (sin distribución WSL, Docker, VirtualBox, VMware
ni Hyper-V). Nada fue contratado. Usa el paquete y los scripts existentes (`install.sh`, `migrate_install.py`,
`initialize_admin.py`, `backup.sh`, `restore.sh`); no hay otra arquitectura.

## 1. Lo que debe proporcionar el propietario
1. **VPS temporal**, con acceso SSH por clave para un usuario con `sudo`:
   - Ubuntu Server **24.04 LTS** x86_64.
   - Mínimo para el ensayo: **2 vCPU, 4 GB RAM, 40 GB SSD**.
   - Primer cliente en producción: 2–4 vCPU, 8 GB RAM y 80 GB SSD, más el almacenamiento externo de backups.
2. **Subdominio** con control de DNS (p. ej., `kardex.cliente.pe`). Un registro `A` (y `AAAA` si hay IPv6) apuntando a la
   IP del VPS, con TTL 300, configurado **antes** de instalar.
3. **Correo de contacto** para Let's Encrypt (avisos de expiración).
4. **Clave pública GPG** del cliente para los backups. La clave privada queda fuera del servidor, con el cliente o con
   el custodio.
5. Autorización explícita para abrir **80/443** al público durante el ensayo. El puerto **22** queda restringido a la IP
   del administrador.
6. Decisión sobre el **almacenamiento externo de backups**: un bucket con versionado u otro servidor.

## 2. Costos que requieren aprobación (referenciales, confirmar al contratar)
| Concepto | Rango referencial |
|---|---|
| VPS de ensayo, 2 vCPU / 4 GB | ~US$ 6–25 por mes según proveedor; se puede destruir al terminar el ensayo, con cobro por horas |
| VPS de producción, 2–4 vCPU / 8 GB | ~US$ 15–50 por mes |
| Dominio (si el cliente no tiene uno) | `.com` ~US$ 10–15 por año; `.pe` ~US$ 30–50 por año |
| Almacenamiento de backups | ~US$ 1–5 por mes para algunos GB con versionado |
| Certificado TLS | US$ 0 (Let's Encrypt automático vía Caddy) |

## 3. Endurecimiento previo (consola del VPS, como el usuario sudo)
```bash
sudo apt-get update && sudo apt-get -y full-upgrade && sudo apt-get -y install unattended-upgrades
sudo dpkg-reconfigure -plow unattended-upgrades
# SSH solo por clave, sin root:
sudo sed -i 's/^#\?PasswordAuthentication .*/PasswordAuthentication no/; s/^#\?PermitRootLogin .*/PermitRootLogin no/' /etc/ssh/sshd_config
sudo systemctl reload ssh
sudo timedatectl set-ntp true
```
PostgreSQL 18, la versión con la que se probó todo el esquema (Ubuntu 24.04 trae la 16). Con el repositorio oficial
PGDG, el paquete `postgresql` que instala `install.sh` resuelve a la 18:
```bash
sudo apt-get -y install postgresql-common && sudo /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh -y
```
Python: se usa `python3` del sistema (3.12). El código no usa APIs de 3.13+ (revisión estática). Que existan wheels
para todas las versiones fijadas en `requirements.txt` se confirma en el paso 5. `pywin32` queda excluido en Linux.

## 4. Copiar y verificar el release
En Windows, desde el repositorio:
1. `npm run build` en `frontend`.
2. `backend/.venv/Scripts/python.exe deploy/scripts/package_release.py <carpeta-nueva-fuera-del-repo>`.

Después, en el servidor:
```bash
scp -r <carpeta> usuario@IP:/tmp/kardex-release           # desde el equipo del propietario
sudo mkdir -p /opt/kardex && sudo mv /tmp/kardex-release /opt/kardex/app
cd /opt/kardex/app && sha256sum -c RELEASE_SHA256SUMS --quiet && echo RELEASE_OK
```

## 5. Instalación
```bash
sudo /opt/kardex/app/deploy/scripts/install.sh kardex.cliente.pe /opt/kardex/app production
```
El script hace lo siguiente:
- Verifica el release.
- Instala PostgreSQL (solo localhost, SCRAM), Python venv con `requirements.txt`, Caddy y ufw.
- Genera los secretos una sola vez en `/etc/kardex` (root:kardex 0640, nunca impresos).
- Crea la base vacía y aplica `migrate_install.py` (head `d0e5f1a2026`, en una transacción).
- Instala los servicios systemd. El worker GRE queda **deshabilitado** (CLI con código 78).
- Activa HTTPS automático y ufw (22/80/443).

Si falla `pip install`, anotar el paquete y la versión: es el dato que falta para fijar el wheel compatible.

## 6. Verificaciones (guardar la salida de cada comando)
```bash
ss -lntp                                   # 5432 y 8020 solo en 127.0.0.1; 80/443 por caddy
sudo caddy validate --config /etc/caddy/Caddyfile
systemctl is-active postgresql kardex-backend caddy; systemctl is-enabled kardex-gre-worker || true
curl -sI https://kardex.cliente.pe | sed -n '1p;/strict-transport/Ip;/content-security/Ip;/x-frame/Ip'
curl -s -o /dev/null -w '%{http_code}\n' https://kardex.cliente.pe/api/usuarios   # 401 sin token
sudo -u postgres psql -d kardex -Atc "select version_num from alembic_version"     # d0e5f1a2026
```
Primer administrador (contraseña temporal escrita solo en la terminal):
```bash
cd /opt/kardex/app/backend && sudo -u kardex /opt/kardex/venv/bin/python /opt/kardex/app/deploy/scripts/initialize_admin.py \
  --expected-db kardex --expected-host 127.0.0.1 --expected-port 5432 \
  --expected-server "$(sudo -u postgres psql -Atc 'select system_identifier from pg_control_system()')" \
  --organization-code CLIENTE --organization-name 'Nombre comercial del cliente'
```
Desde un navegador remoto autorizado, sobre `https://kardex.cliente.pe` (1440 y 375 px):
1. Login del administrador y cambio de contraseña.
2. Configurar empresa, crear almacén, proyecto, proveedor y producto.
3. **Administración → Usuarios**: crear un usuario ALMACEN. **Asignaciones**: asignarlo al proyecto.
4. Login como ALMACEN: opera, y la URL `/administracion` redirige al dashboard.
5. Guías: listado y detalle. El panel GRE muestra «no transmitido».

## 7. Backup cifrado y restauración
```bash
gpg --import cliente-backup-public.asc
echo 'KARDEX_BACKUP_RECIPIENT=<huella>' | sudo tee /etc/kardex/backup.env
sudo systemctl edit kardex-backup.service      # añadir: [Service] EnvironmentFile=/etc/kardex/backup.env
sudo systemctl start kardex-backup.service && ls -l /var/backups/kardex/
sudo systemctl enable --now kardex-backup.timer
```
Restauración, en el equipo que tiene la clave privada, o importándola temporalmente:
```bash
sudo /opt/kardex/app/deploy/scripts/restore.sh /var/backups/kardex/kardex-<TS>.tar.gpg kardex_restaurado /var/lib/kardex/storage_restaurado
sudo -u postgres psql -d kardex -Atc "select count(*) from usuarios; select count(*) from productos"
sudo -u postgres psql -d kardex_restaurado -Atc "select count(*) from usuarios; select count(*) from productos"
```
Los conteos y los archivos deben coincidir. La base restaurada se elimina después del ensayo.

## 8. Reinicio y persistencia
Ejecutar `sudo reboot` y luego `systemctl is-active postgresql kardex-backend caddy`. Después, iniciar sesión otra vez
y comprobar que los datos del paso 6 siguen presentes.

## 9. Actualización y reversión
- **Actualización:**
  1. Ejecutar `backup.sh` (o el servicio).
  2. Detener `kardex-backend`.
  3. Copiar el release nuevo a `/opt/kardex/releases/<versión>` y verificar sus sumas.
  4. Apuntar `/opt/kardex/app` a esa carpeta.
  5. Aplicar solo las migraciones indicadas por el release. Para `c8f4…→d0e5…` en una instalación previa, usar
     `upgrade_gre_official.py upgrade` con identidad.
  6. Iniciar el servicio y verificar el §6.
- **Reversión:**
  1. Volver `/opt/kardex/app` al release anterior.
  2. Base de datos: la del backup previo, con `restore.sh` en una base nueva y cambio controlado de `DATABASE_URL`. Para
     la revisión GRE sin filas oficiales también sirve `upgrade_gre_official.py downgrade`.

## 10. Criterio de cierre (lo que hay que devolver para declarar PASS)
Hay que devolver:
- las salidas de §4–§8;
- las capturas del §6 a 1440 y 375 px;
- el listado de `/var/backups/kardex`;
- los conteos de la restauración;
- la evidencia del reinicio.

Con todo eso: LINUX_REHEARSAL = PASS, HTTPS_REAL = PASS (certificado público válido y cabeceras), y
ENCRYPTED_BACKUP_RESTORE = PASS. Sin ejecutarlo en Linux, permanecen PENDING. Al final del ensayo se destruye el VPS
temporal (o se conserva como producción, previa decisión del propietario).
