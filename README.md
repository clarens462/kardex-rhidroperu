# Ganvexa Kardex V10 — candidata instalable

Sistema de gestión de almacenes, compras y seguridad (HSE) para empresas constructoras y de servicios en el Perú.
Lleva el kardex valorizado (FIFO) de varias empresas y almacenes, el ciclo completo de compras, las entregas a obras
con guía de remisión electrónica (GRE) y la administración de usuarios con roles y permisos por organización.

> **Estado de esta versión:** candidata instalable (`v10.0.0-rc.instalable.1`). Funciona y se instala desde cero, pero
> **todavía no está declarada apta para producción en Internet**: quedan tres hallazgos de la auditoría de seguridad por
> validar y la compuerta de autorización v6 debe recertificarse. Detalle en [ESTADO_SEGURIDAD.md](ESTADO_SEGURIDAD.md).

## Qué hace

| Área | Funciones |
| --- | --- |
| **Inventario y almacenes** | Varios almacenes por organización (principal, EPP, botiquín, kit), stock en tiempo real, ingresos, salidas, ajustes positivos y negativos con simulación previa, anulaciones auditadas, inventario físico y cierre, valorización FIFO por lotes, validador de integridad del kardex, reportes y tablero ejecutivo con exportación. |
| **Compras** | Requerimientos por área (con catálogo por área y excepciones), cotizaciones con documentos, órdenes de compra con aprobación configurable, empresa compradora explícita con datos fiscales congelados, recepciones parciales, pagos, documentación de compra e historial. |
| **Proveedores** | Maestro de proveedores con RUC validado y portal de proveedores (consulta de sus órdenes de compra). |
| **Proyectos / obras** | Obras por empresa, asignación de usuarios a obras, entregas y devoluciones por obra. |
| **Entregas y GRE** | Entregas con política de aprobación interna, guía de remisión remitente: datos desde los maestros (conductores, vehículos, ubigeo), XML, vista previa y PDF. **GRE DEMO**: simulador SUNAT local para practicar sin enviar nada. La emisión real ante SUNAT está **desactivada** y requiere una habilitación separada y revisada. |
| **Seguridad y salud (HSE)** | Trabajadores y cargos, matriz de EPP, entregas y devoluciones de EPP con inspección y reintegro FIFO, activos HSE, inspecciones y checklists, MAAR con evidencias, reposiciones y botiquín. |
| **Administración** | Usuarios, seis roles del sistema (ADMIN, ALMACÉN, CONSULTA, CONTABILIDAD, HSE, PROVEEDOR) y permisos finos delegables, áreas de la empresa, varias empresas gestionadas por organización, perfil y logo, módulos activables por organización, auditoría de cada operación. |
| **Organizaciones** | Cada organización cliente es un ámbito aislado (sus usuarios no ven datos de otra). Un operador de plataforma puede dar de alta organizaciones adicionales en la misma instalación. |

## Instalar

| Dónde | Guía | Resumen |
| --- | --- | --- |
| **Windows (equipo o servidor local)** | [INSTALACION_WINDOWS.md](INSTALACION_WINDOWS.md) | Doble clic en `Instalar-Kardex.cmd`, luego `Abrir-Kardex.cmd` o el acceso directo **GANVEXA KARDEX V10**. |
| **Linux con Docker (VPS, p. ej. Contabo)** | [INSTALACION_DOCKER.md](INSTALACION_DOCKER.md) | `deploy/cloud-demo/scripts/instalar.sh` (hoy configurado como DEMO con datos ficticios). |

Una instalación nueva **empieza vacía**: crea la base de datos, el esquema completo, los roles, permisos y catálogos
técnicos, y la organización y el administrador que usted escribe. No carga empresas, productos, compras ni movimientos de
ejemplo. Los datos DEMO solo se cargan si se elige explícitamente el perfil DEMO.

## Uso diario en Windows

- **Abrir:** `Abrir-Kardex.cmd` (o el acceso directo del escritorio). Usa lo que ya esté funcionando, inicia lo que falte y abre
  el navegador en `http://127.0.0.1:60787`. Después de reiniciar Windows basta con volver a hacer doble clic.
- **Detener:** `Detener-Kardex.cmd`. Detiene solo los procesos de esta instalación; los datos se conservan.
- **Respaldar:** `backend\.venv\Scripts\python.exe instalacion\windows\kardex_windows.py respaldar` (ver [RESPALDOS.md](RESPALDOS.md)).

## Documentación

| Documento | Contenido |
| --- | --- |
| [ARQUITECTURA.md](ARQUITECTURA.md) | Componentes, procesos, carpetas y puertos. |
| [BASE_DE_DATOS.md](BASE_DE_DATOS.md) | PostgreSQL, roles de base, migraciones, datos técnicos frente a datos de la empresa. |
| [RESPALDOS.md](RESPALDOS.md) | Respaldo, verificación y restauración. |
| [ACTUALIZACION.md](ACTUALIZACION.md) | Cómo actualizar sin perder datos. |
| [ESTADO_SEGURIDAD.md](ESTADO_SEGURIDAD.md) | Controles vigentes, hallazgos pendientes y qué falta para producción. |
| [CAMBIOS_VERSION.md](CAMBIOS_VERSION.md) | Qué contiene esta versión frente al `master` anterior. |
| `deploy/` | Despliegue Linux/Docker, GRE oficial, respaldos y ensayos de servidor. |
| `.kardex-ai/` | Reglas de desarrollo, decisiones, contratos sellados y compuertas de autorización. |

## Tecnología

Backend Python 3.14 (FastAPI, SQLAlchemy, Alembic, psycopg) · Web React 19 + TypeScript + Vite · PostgreSQL 18 ·
Docker Compose + Caddy para Linux.

## Repositorio privado

Este repositorio es privado. No se versionan bases de datos, `pgdata`, respaldos, secretos, certificados ni
credenciales: las instalaciones los generan localmente fuera del código.
