# Recepción física parcial V10 — especificación aprobada

ESTADO=APPROVED_BY_OWNER. Respuesta explícita: «Incluir parcialidad; apruebo la propuesta». Autoriza el diseño y la migración aditiva en el candidato y ensayos desechables; no instalaciones persistentes.

## Diferencia comprobada

El flujo F11 de `D:/proyectos/kardex-rhidroperu/docs/product/KARDEX_RHIDROPERU_FLUJO_MAESTRO_V6.md` requiere ingresar solo cantidades físicamente aceptadas y dejar saldo de recepción. El contrato implementado en `CompraDesdePagoCrear` y `compra_requerimiento.registrar_compra_desde_pago` recibe todas las unidades de un pago y enlaza una sola compra mediante `movimientos_financieros.compra_movimiento_id`.

El corte actual permite recibir pagos parciales distintos (ensayo real6+4 unidades), pero no recibir, por ejemplo,4 unidades de un pago de6 y las2 restantes después. No se debe presentar ese ensayo como prueba de recepción física parcial independiente del pago. Tampoco se debe registrar un ingreso de6 si solo llegaron4.

## Propuesta mínima para completar F11 sobre el flujo actual

1. Conservar permisos, almacén/proyecto y límite de cantidades pagadas del flujo vigente. No habilitar aquí recepciones sin pago, nuevas reglas de crédito, pagos automáticos ni cambios de importes/saldos financieros.
2. Extender el POST existente desde pago con cantidades físicamente aceptadas por detalle y clave de idempotencia. No añadir otra ruta o módulo. Reutilizar el ingreso de compra y sus lotes/costos FIFO, validaciones documentales y auditoría.
3. Cantidad aceptada positiva y de la unidad correcta, menor o igual al saldo pagado no recibido/reservado. Mostrar recibido, pendiente y aceptado ahora antes de confirmar. Conservar motivo/evidencia de faltante, rechazo o daño según el alcance documental que se apruebe.
4. Añadir una relación persistente entre pago, cada movimiento de recepción y sus detalles. La referencia única actual no representa varias recepciones: se necesita una migración aditiva, probada solo en PostgreSQL desechable, con identidad de tenant y referencias verificadas. No alterar compras, pagos, cantidades o lotes históricos.
5. Conservar el enlace histórico de una compra por pago para los registros anteriores; consultarlo como hecho existente. No inventar recepciones ni cantidades históricas. Las recepciones nuevas utilizarían el registro múltiple; definir explícitamente la compatibilidad de la referencia antigua antes de implementarlo.
6. Bloquear el pago durante validación/registro. Reintentos con la misma clave devuelven el resultado existente; dos peticiones concurrentes no pueden superar el saldo recibido. Anulaciones conservan sus documentos y deben recalcular el saldo desde movimientos válidos, sin duplicar restituciones.
7. Un inventario físico abierto sigue encolando el ingreso. Las cantidades pendientes deben reservar el saldo recibible; la cola no registra stock anticipadamente ni permite duplicar un mismo ingreso. Reutilizar su procesador y atribución originales.

## Prueba requerida

Pago6, primera recepción4, saldo físico2 y saldo financiero sin cambios; segunda recepción2; exceso rechazado; reintentos/concurrencia sin doble ingreso; cierre de inventario con una sola aplicación; anulaciones consistentes; dos empresas aisladas; operación por UI y PostgreSQL reales; comparación de documentos/lotes históricos antes y después de la migración.

## Decisión recibida y resultado

El propietario confirmó que esta certificación incluye F11 y aprobó la propuesta y su migración aditiva. Implementación: d7e8f9a0b1c2, relaciones recepciones_pago/recepcion_pago_detalles, POST existente ampliado e interfaz de cantidades aceptadas. Se conservan las referencias históricas sin backfill. La evidencia y el estado final se registran en CIERRE_FUNCIONAL_KARDEX_V10.md; no se ha migrado ninguna instalación persistente.
