# Kardex V1 — despliegue web por cliente (una empresa por instalación)

## 1. Arquitectura propuesta (bajo costo)
- **1 VPS Linux por cliente** (Ubuntu 24.04 LTS, 2 vCPU / 4 GB RAM / 80 GB SSD; referencia: USD 10–25/mes en un proveedor con centro de datos en América).
- **Caddy**: único servicio público (puertos 80/443). Obtiene y renueva el certificado HTTPS automáticamente y aplica cabeceras de seguridad (HSTS, CSP, nosniff, frame DENY).
- **Frontend**: compilado (`frontend/dist`) y servido como archivos estáticos por Caddy.
- **Backend FastAPI**: servicio systemd `kardex-backend`, en `127.0.0.1:8020`, usuario sin privilegios y sistema de archivos de solo lectura salvo `/var/lib/kardex`.
- **PostgreSQL**: en el mismo servidor, `listen_addresses=localhost` y autenticación SCRAM. Nunca se publica.
- **Worker GRE**: servicio separado `kardex-gre-worker`, **instalado deshabilitado** y condicionado al archivo `/etc/kardex/GRE_WORKER_APROBADO`. Tiene identidad propia (sin BYPASSRLS).
- **Backups**: diarios por timer systemd, cifrados con la clave **pública** del cliente; la clave privada queda fuera del servidor. Se conservan 14 copias y deben copiarse fuera del servidor.
- **Firewall (ufw)**: solo SSH, 80 y 443.
- **Sin rutas de Windows**: todo vive en `/opt/kardex`, `/etc/kardex`, `/var/lib/kardex` y `/var/backups/kardex`.

## 2. Requisitos que decide/contrata el propietario (no ejecutado)
1. Contratar el VPS y el dominio, o el subdominio del cliente. Es un costo y requiere autorización.
2. Crear un registro DNS `A` del dominio hacia la IP del VPS.
3. Habilitar acceso SSH con clave, sin contraseña.
4. Generar en el equipo del responsable del cliente la clave GPG de backups (`gpg --quick-gen-key "Kardex backups <cliente>" rsa4096 encr 3y`). Solo se exporta la **pública** al servidor.

## 3. Instalación
```bash
# En la máquina de compilación (Node 22+), desde fuentes revisadas:
deploy/scripts/build_release.sh /ruta/release
# Copiar /ruta/release al servidor como /opt/kardex/app y luego, como root:
/opt/kardex/app/deploy/scripts/install.sh kardex.cliente.pe /opt/kardex/app
```
`install.sh` hace lo siguiente:
- instala los paquetes y crea los usuarios del sistema;
- genera los secretos (nunca los imprime);
- configura PostgreSQL solo en localhost;
- crea la base vacía y aplica el esquema con `migrate_install.py`, que sigue el procedimiento escalonado de roles GRE ya ensayado, en una sola transacción con la prueba oficial de instalación limpia;
- instala los servicios, activa HTTPS y el firewall.

`build_release.sh` compila el frontend y empaqueta las fuentes actuales, incluidos cambios sin commit. `RELEASE.json` registra HEAD y hashes por archivo; `RELEASE_SHA256SUMS` permite verificarlos. No copia bases, storage, entornos virtuales, claves ni `.env`; rechaza enlaces y destinos existentes. El paquete queda pendiente de revisión del propietario. No necesita hacer commit para ensayarlo localmente.

Para ensayar solo el empaquetado después de un build aprobado: `python deploy/scripts/package_release.py /ruta/nueva/fuera-del-repositorio`. Verifique con `sha256sum -c RELEASE_SHA256SUMS` dentro del paquete. El destino debe ser nuevo y estar fuera del checkout.

## 4. Primer administrador
```bash
cd /opt/kardex/app/backend
sudo -u kardex /opt/kardex/venv/bin/python /opt/kardex/app/deploy/scripts/initialize_admin.py \
  --expected-db kardex --expected-host 127.0.0.1 --expected-port 5432 --expected-server <system_identifier>   --organization-code <CODIGO_CLIENTE> --organization-name '<Nombre comercial>'
```
La contraseña temporal se escribe en la terminal; no se pasa por argumentos ni por logs.

Una instalación = una organización cliente (base, storage, secretos y respaldos propios). El paso crea la organización,
sus áreas base, los roles de sistema (ADMIN, ALMACEN, HSE, CONTABILIDAD, CONSULTA, PROVEEDOR) con su matriz aprobada,
el administrador inicial con sus capacidades personales aprobadas (almacenes, definiciones de roles, GRE y transporte
acotados a su organización; empresas) y un registro de auditoría `INSTALACION_INICIAL`. Es idempotente y rechaza una
segunda organización en la misma base. El stock se otorga por almacén, nunca por rol. Un RUC no habilita GRE oficiales.

## 5. Actualizaciones
1. Ejecutar `backup.sh`.
2. Detener `kardex-backend`.
3. Copiar el nuevo release.
4. Aplicar solo las migraciones revisadas para esa versión, con el procedimiento que acompañe al release.
5. Iniciar el servicio y verificar.

Nunca se ejecuta `alembic upgrade` sin revisión: algunas revisiones requieren superusuario o roles concretos.

Instalación existente en `c8f4e2a6d1b3` (anterior a la persistencia GRE oficial): como superusuario PostgreSQL, tras el
backup y con el backend detenido, `KARDEX_SU_URL=... python deploy/scripts/upgrade_gre_official.py upgrade --database kardex
--port 5432 --system-identifier <id> --data-directory <ruta>`. Ejecuta la revisión `d0e5f1a2026` con Alembic (queda
registrada en `alembic_version`, sin `stamp`), en una sola transacción y verificando identidad, restricciones, RLS y roles.
`downgrade` es la recuperación y se niega si existen filas oficiales. Ensayado sobre el piloto (ver diagnóstico
`pilot-migration-v1`). Las instalaciones nuevas ya quedan en `d0e5f1a2026` con `migrate_install.py`.

## 6. Backups y recuperación
```bash
gpg --import cliente-backup-public.asc
echo 'KARDEX_BACKUP_RECIPIENT=<huella>' > /etc/kardex/backup.env
# agregar EnvironmentFile=/etc/kardex/backup.env en kardex-backup.service
systemctl enable --now kardex-backup.timer
```
- Para **restaurar**: `restore.sh <archivo.tar.gpg> kardex_restaurado [dir_storage]`. El comando se ejecuta en el equipo que tiene la clave privada, o en el servidor importándola temporalmente.
  - Siempre restaura en una base **nueva**; se niega a sobrescribir una existente.
  - `pg_dump` no incluye roles: en un servidor nuevo, ejecutar primero `install.sh` (crea `kardex_app` y los roles GRE de
    `deploy/sql/ROLES_PRESTEP.sql`) o aplicar un `pg_dumpall --globals-only --no-role-passwords` guardado junto al backup;
    el dueño del event trigger `gre5e_protect_drop` debe ser un superusuario. Las contraseñas se reponen desde la custodia.
  - Verifica los SHA-256 y, después de revisar los datos, se cambia `DATABASE_URL` de forma controlada.
- **Prueba mensual obligatoria:** restaurar el último backup en una base nueva y comparar los conteos.
- **Fuera del servidor:** copiar diariamente `/var/backups/kardex` a otro almacenamiento (por ejemplo, un bucket con versionado). Viaja cifrado.

## 7. Operación y monitoreo
- **Logs:** `journalctl -u kardex-backend`; accesos en `/var/log/caddy/kardex-access.log` (rotado).
- **Salud:** un monitor externo gratuito (por ejemplo, un servicio de uptime HTTP) sobre `https://dominio/`; alerta por correo al responsable.
- **Parches:** `unattended-upgrades` para seguridad del sistema operativo; la actualización de Kardex se hace por release.

## 8. GRE SUNAT real (bloqueado hasta aprobación)
Checklist de conexión del primer cliente: [GRE_OFICIAL_CHECKLIST.md](GRE_OFICIAL_CHECKLIST.md).

El conector productivo (`app/services/gre5e/sunat_real.py`) no hace tráfico sin una **Habilitación** escrita. Esa habilitación es por RUC, con modo `SOLO_TOKEN` o `EMISION`, tiene vigencia, responsable y referencia, y fija el perfil OAuth y la representación de hashZip.

Para pasar a producción hacen falta:
- los certificados de la CA emisora y el ancla SUNAT para verificar CDR;
- las credenciales SOL de la aplicación, en custodia;
- el archivo `/etc/kardex/GRE_WORKER_APROBADO`.

`app.services.gre5e.worker` integra el coordinador y outbox existentes con el cliente HTTPS exclusivamente para ensayos por loopback. El proceso productivo sale con código 78 sin cargar secretos ni abrir conexiones; systemd no lo reinicia para ese código. La migración sucesora del outbox (`d0e5f1a2026`) ya forma parte del historial Alembic; siguen pendientes la custodia, el perfil SUNAT y la autorización de conexión. Ningún resultado simulado se convierte en aceptación oficial. Ver `STATUS.md`.

Ensayo sin publicación: ver [LINUX_REHEARSAL.md](LINUX_REHEARSAL.md). El modo `rehearsal` exige dependencias/wheels locales y solo configura HTTPS de loopback. El lector de inicialización mantiene DATABASE_URL/JWT fuera de argumentos. La restauración valida miembros y hashes, rechaza enlaces/traversal y se niega a sobrescribir storage existente.
