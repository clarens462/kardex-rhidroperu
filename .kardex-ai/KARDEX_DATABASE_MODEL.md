# Kardex RHidroperu — Database Model

## Verified technology

ORM:
SQLAlchemy 2.0.52

Migrations:
Alembic 1.19.2

Target database:
PostgreSQL via psycopg 3.3.5

## Schema freshness warning

The current context includes a real `DB_SCHEMA.json` containing 53 tables, but that database diagnostic belongs to an earlier `.ai/snapshot` and may lag the source/migrations captured on 2026-10-01.

Therefore:
- model/migration source = VERIFIED;
- live DB schema = STALE until rechecked against the running PostgreSQL instance.

Do not apply schema-changing work using `DB_SCHEMA.json` alone.

## Existing entity families observed

Shared / cross-domain:
- usuarios
- proyectos
- productos
- almacenes
- proveedores
- auditoria

Warehouse / inventory:
- stock_almacen
- movimientos
- movimiento_detalles
- lotes
- consumos_fifo
- inventarios_fisicos
- inventario_fisico_detalles
- operaciones_pendientes_inventario

Purchases / requisitions:
- requerimientos
- requerimiento_detalles
- requerimiento_eventos
- areas_requerimiento
- areas_requerimiento_almacenes
- catalogo_requerimiento_productos
- cotizaciones
- cotizacion_detalles
- cotizacion_archivos
- ordenes_compra
- orden_compra_detalles
- orden_compra_respuestas_proveedor
- documentos_compra
- expedientes_compra
- movimientos_financieros
- movimiento_financiero_detalles
- movimiento_financiero_archivos

HSE:
- productos_epp
- tipos_epp
- cargos
- trabajadores
- matrices_epp
- matriz_epp_detalles
- entregas_epp
- entregas_epp_detalles
- activos_hse
- activos_hse_asignaciones
- inspecciones_hse
- inspeccion_hse_detalles
- checklists_hse
- checklist_hse_items
- reposiciones_hse
- maar_reportes
- maar_seguimientos
- maar_evidencias

Import/control support:
- importaciones_archivo
- importacion_referencias
- importacion_incidencias

## Normalization patterns worth preserving

Verified schema demonstrates useful reuse/normalization patterns, including:
- HSE assets can reference shared `productos`;
- HSE assets can reference shared inventory `lotes`;
- module-specific EPP information specializes shared product concepts through `productos_epp`;
- HSE assignments reference shared `proyectos`, `trabajadores` and `usuarios`.

These patterns support the modular strategy: reuse a shared entity when the business concept is truly the same rather than creating module-specific duplicates.

## Mandatory schema-change gate

Before any new table/column/relationship:
1. search existing models;
2. search existing migrations;
3. search live/current schema when required;
4. identify semantic duplicates;
5. identify Core vs module ownership;
6. define PK/FK/unique/check constraints;
7. review indexes based on actual query patterns;
8. review backward compatibility;
9. define additive migration where practical;
10. verify migration head and runtime DB before applying.

## Future roles / permissions / modules

Requirement is confirmed, but exact schema is intentionally NOT frozen.

Future data model must support:
- administrator-managed roles;
- granular permissions;
- role-to-permission assignment;
- user effective authorization;
- commercial module entitlement/enablement;
- separation between module entitlement and operation permission.

Do NOT immediately create tables named `roles`, `permissions`, `modules`, etc. solely from this document.

When implementation begins, first inspect:
- existing `usuarios.rol`;
- existing role checks;
- supplier access model;
- current customer/organization model (if any);
- migration path for existing accounts;
- whether single-role or multi-role users are required;
- whether module enablement is per installation, organization, tenant or another business entity.

The final normalized design must be chosen from those verified requirements.