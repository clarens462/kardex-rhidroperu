# Devoluciones EPP V10 — política aprobada con inspección

EPP_RETURNS_POLICY=APPROVED_WITH_INSPECTION
EPP_REUSE_POLICY=APPROVED
EPP_STOCK_REINTEGRATION=ALLOWED_ONLY_AFTER_AUTHORIZED_APPROVAL

El propietario aprobó devolución por trabajador, inspección y reincorporación controlada, incluida una migración aditiva cuando sea necesaria. Esta aprobación sustituye el estado pendiente del corte b261c42. La regla contable específica también fue aprobada: ver VALORACION_REINCORPORACION_EPP_V10.md. No se vuelve a solicitar aprobación de la política de reutilización.

## Reuse Gate verificado

Contrato de entrega existente: backend/app/models/entrega_epp.py, schemas/entrega_epp.py y services/entrega_epp.py; dotación/historial: EppDotacion.tsx. La entrega identifica trabajador, proyecto del evento, documento, producto, cantidad y detalle de movimiento, conservando consumos FIFO y costos/lotes originales. No se cambia la vida útil ni la dotación histórica.

La devolución general usa el mayor costo histórico y el almacén PRINCIPAL; no conserva la relación de trabajador y condición del EPP. Por eso no se aplica automáticamente. El almacén EPP sigue determinado por su función operativa y empresa, sin códigos fijos ni almacenes ficticios.

## Implementación de custodia e inspección

- Documento DEV-EPP, empresa, trabajador, entrega/detalle y consumo/lote originales; cantidad entregada, ya devuelta, devuelta ahora, fecha, motivo, estado físico y receptor autenticado. Snapshot inmutable de referencias y costos históricos; nunca un costo introducido por el cliente.
- Bloqueos en orden movimiento→detalle→consumo; suma acumulada limitada tanto por detalle entregado como por lote consumido. UUID por devolución; reintentos no crean otro registro. Constraints y triggers adicionales en PostgreSQL.
- La recepción queda PENDIENTE_INSPECCION, físicamente en custodia y fuera de stock disponible. No es un ajuste ni una entrega negativa; no altera lotes, consumos o costos originales.
- Cada producto EPP parte con reutilización bloqueada. Un responsable de maestros documenta las condiciones/referencias de categoría y fabricante. APTO exige esa habilitación y condición BUENO/USADO; DANADO/INUTILIZABLE no admiten APTO. NO_APTO exige destino y observaciones, sin stock.
- La inspección conserva fecha, responsable, resultado, observaciones, destino y snapshot de condiciones. No se sobrescribe una inspección emitida. Repetir el mismo envío no crea otra.
- Permisos existentes y módulo HSE contratado: registrar=entregas.crear; inspeccionar=inspecciones.crear; configurar condiciones=productos.editar+tipos.editar; anular=movimientos.anular; aprobar reincorporación=reposiciones.crear. Todos conservan frontera ADMIN/HSE y ámbito de empresa/proyecto. Recibir no concede inspeccionar ni reincorporar.
- Anulación documentada de custodia sin tocar stock; conserva inspección/auditoría y reabre únicamente la cantidad retornable. Una entrega original con devoluciones vigentes no puede anularse para duplicar existencias.
- Interfaz en la sección existente /hse/epp?tab=devoluciones, con tablas, formularios y diálogos ERP reutilizados, paginación servidor, bloqueo de doble envío y protección de edición pendiente. Sin nueva identidad visual.

## Reincorporación y valoración

APTO no equivale a ingreso de inventario. La valoración específica fue aprobada expresamente: «Apruebo conservar el costo FIFO original». Se implementa autorización independiente con reposiciones.crear, movimiento/lote nuevo al costo del consumo identificado y trazabilidad en epp_reincorporaciones. La fecha/clave se confirman por formulario; el cliente no puede introducir costos o cantidades nuevas. Se conservan autorización e historial de anulaciones sin reescribir documentos previos.

Una reincorporación vigente impide otro ingreso y la anulación de custodia. La anulación del ingreso solo procede antes de consumir su lote: revierte stock a custodia APTO y conserva el evento original. Reintentar la clave anulada no reingresa; una autorización posterior requiere otra clave. Se bloquean inventario físico activo, inspección no apta, fabricante/categoría no permitidos, catálogo cambiado y falta de permiso independiente. La segunda entrega utiliza el FIFO existente y permite identificar el lote recuperado consumido.


## Evidencia y límites

Pruebas nuevas y matriz: D:/KardexEppReturnsV10; resultados definitivos en el informe de cierre. Ensayos PostgreSQL/API/frontend reales, migración D7→E8 y desde vacío; no modificar instalaciones persistentes. Las481 verificaciones previas se preservan como referencia y solo se repiten dependencias afectadas.

El indicador de anulación y su guardia comprueban cualquier consumo posterior del lote propio autorizado, aunque pertenezca a un proyecto no asignado. Solo consultan existencia; no revelan los detalles de ese proyecto. Evidencia final:100 verificaciones focalizadas PASS, compilación PASS y86/86 controles del candidato. Ver CIERRE_FUNCIONAL_KARDEX_V10.md.
