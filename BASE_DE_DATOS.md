# Base de datos

PostgreSQL 16 o superior (probado con 18). Una base por instalación (`kardex`; `kardex_demo` en el perfil DEMO).
Esquema completo: **100 tablas** en la cabeza de migración **`f3a4b5c6d7e8`**.

## Roles de PostgreSQL

| Rol | Tipo | Uso |
| --- | --- | --- |
| `postgres` | superusuario | Solo instaladores, respaldos y mantenimiento. La API nunca lo usa. |
| `kardex_app` | login sin privilegios especiales | Dueño de la base; conexión de la API. Hereda `kardex_gre_backend` sin poder cambiar de rol. |
| `kardex_gre_owner`, `kardex_gre_backend`, `kardex_gre_worker` | grupos sin login | Separan los objetos de la persistencia GRE oficial (`deploy/sql/ROLES_PRESTEP.sql`). |
| `gre_official_worker` | login | Worker GRE oficial (hereda `kardex_gre_worker`, sin BYPASSRLS). |
| `gre_demo_w_<org>_<empresa>` | login (solo DEMO) | Un worker por empresa para el simulador (`init_demo.py gre`). |

Las contraseñas se generan al instalar, se guardan en `Datos\secrets` (Windows) o `deploy/cloud-demo/secrets` (Docker) y
se fijan con verificadores SCRAM calculados en el cliente: el texto en claro no viaja en el SQL.

## Instalación de una base nueva

El instalador de Windows y el de Docker ejecutan la misma secuencia:

1. `init_demo.py permisos --solo-roles`: crea `kardex_app`, los grupos GRE y el worker oficial.
2. `CREATE DATABASE … OWNER kardex_app` y `REVOKE ALL … FROM PUBLIC`.
3. `backend/scripts/instalar_cliente.py`, que exige la identidad exacta del servidor (base, host 127.0.0.1, puerto y
   `system_identifier`) y una base vacía, y luego:
   - aplica toda la secuencia de migraciones (`install_clean.install`) y comprueba el catálogo técnico esperado;
   - crea la organización, sus seis roles con la matriz aprobada y el administrador con sus permisos (`bootstrap_admin`);
   - registra la empresa principal, almacenes, obras, áreas de requerimiento y módulos que indica la configuración.

`instalar_cliente.py` se niega a tocar una base que no esté vacía: **no** sirve para actualizar.

## Datos técnicos frente a datos de la empresa

Resultado medido en una instalación nueva (perfil EMPRESA, 28-11-2026):

| Clase | Tablas con filas | Origen |
| --- | --- | --- |
| **Técnicos indispensables** | `permisos` (142), `asignaciones_permiso` (326), `permiso_tipos_alcance` (36), `alcances_permiso` (17), `roles` (6), `modulos` (8), `alembic_version` (1) | Migraciones y matriz aprobada |
| **Configuración escrita por quien instala** | `tenants` (1), `empresas_gestionadas` (1), `almacenes`, `areas_requerimiento`, `areas_requerimiento_almacenes`, `areas_organizacionales` (2), `tenant_modulos`, `usuarios` (solo el administrador) | Asistente o `--config` |
| **Auditoría** | `auditoria` | Registro de la instalación inicial |
| **Datos de negocio** | `productos`, `proveedores`, `movimientos`, `lotes`, `stock_almacen`, `requerimientos`, `ordenes_compra`, `guias_remision`, `proyectos`, `trabajadores`… | **0 filas**: los registra la empresa al usar Kardex |

Los datos DEMO (`deploy/cloud-demo/init/sembrar_demo.py`) se cargan por la API real y solo con el perfil DEMO.

## Migraciones

- `backend/migrations/versions/` (94 revisiones) y `deploy/migrations/d0e5f1a2026_official_persistence.py` (persistencia
  GRE oficial, requiere superusuario). La secuencia escalonada está en `backend/scripts/install_clean.py` (`STAGES`).
- Las migraciones del proyecto son **aditivas**. Aun así, ninguna actualización automática las aplica: `kardex_windows.py
  actualizar` y `deploy/cloud-demo/scripts/actualizar.sh` se detienen si la versión nueva trae migraciones
  ([ACTUALIZACION.md](ACTUALIZACION.md)).
- `alembic upgrade` sin el procedimiento revisado está desaconsejado: el modo «instalación limpia» exige una transacción
  con identidad verificada (`backend/migrations/installation_mode.py`).

## Integridad

`GET /api/integridad` comprueba que el stock coincida con los lotes, que los consumos FIFO y costos sean coherentes y que
no haya lotes o stocks inválidos. `instalacion/windows/prueba_humo.py` lo incluye.

## Recibo de ensayo (solo DEMO)

`Datos\aplicacion\recibo_ensayo.json` declara la instancia como sintética y desechable; está firmado con el secreto JWT y
ligado al `system_identifier` del clúster y al nombre de la base. Sin él (o en otra base) el servidor no habilita salidas
de ensayo. Nunca debe crearse en una instalación con datos reales.
