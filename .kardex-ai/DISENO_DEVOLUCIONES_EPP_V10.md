# Devoluciones EPP V10 — diseño pendiente de aprobación

EPP_RETURNS_POLICY=PENDING_APPROVAL
EPP_RETURN_TRACEABILITY=NOT_IMPLEMENTED
EPP_REUSE_POLICY=PENDING_APPROVAL
EPP_STOCK_REINTEGRATION=DISABLED

El propietario autorizó documentar este diseño y continuar el cierre de los demás procesos. No se implementa una devolución, permiso, migración ni reintegro por este documento.

## Contrato de entrega recuperado

La especificación técnica vigente se conserva en `backend/app/schemas/entrega_epp.py`, `backend/app/models/entrega_epp.py`, `backend/app/services/entrega_epp.py` y la dotación/historial en `frontend/src/components/EppDotacion.tsx`. La entrega identifica trabajador, cargo/matriz usados, evento/proyecto, documento, productos/cantidades, movimiento y detalle de movimiento. La respuesta expone costos, lotes y consumos FIFO por detalle. El proyecto corresponde al evento; no es un proyecto permanente del trabajador. El almacén se obtiene por su función operativa EPP y contexto empresarial; no debe convertirse en un identificador fijo.

Se recuperaron además las pruebas históricas `D:/proyectos/kardex-rhidroperu/.kardex-ai/diagnostics/chat-v80-entrega-epp-inspection/V80_ENTREGA_EPP_INSPECTION.json` y `.../chat-v80-entrega-epp-runtime-proof/V80_ENTREGA_EPP_RUNTIME_PROOF.json`. Son evidencia del contrato de autorización/servicio de aquella versión, no certificación funcional del candidato actual. No se localizó un documento funcional independiente de devoluciones aprobado en la búsqueda acotada. Las reglas nuevas del propietario prevalecen.

## Diseño propuesto

1. Registrar un hecho de devolución enlazado a la entrega y a cada detalle original. Mantener trabajador, producto y cantidad emitida de ese origen; no deducirlos del catálogo actual ni aceptar enlaces entre empresas.
2. Conservar fecha, motivo, condición física, responsable autenticado de recepción, destino/custodia, inspección cuando corresponda y auditoría. Mostrar cantidad entregada, previamente devuelta y saldo retornable antes de confirmar.
3. Bloquear el detalle original durante el registro y comprobar la suma de devoluciones confirmadas más la nueva cantidad. No superar lo entregado. Un exceso requiere una operación correctiva distinta, previamente autorizada.
4. Mantener una clave de idempotencia y un historial de estados. Un reintento no crea otra devolución. No representar una devolución mediante entrega negativa, ajuste genérico o anulación de la entrega original.
5. Separar custodia física y stock utilizable. Registrar una devolución no crea lote ni incrementa `stock_almacen`; no borra/modifica `consumos_fifo`, costos, lotes históricos o documento de entrega.
6. Estados conceptuales del propietario: recibido pendiente de evaluación; apto para reutilización cuando una política lo permita; no apto; disposición final. Ninguno habilita hoy un reintegro automático.
7. Reutilizar identificación de trabajador, detalle de entrega, proyecto del evento, almacén EPP configurable y auditoría. Una futura capacidad de devolución deberá aprobar su política de roles/alcances; no reutilizar automáticamente el permiso de devolución general ni ampliar autorizaciones existentes.

## Decisiones pendientes

- Qué tipos de EPP usados admiten reutilización y bajo qué norma/política; qué inspección, evidencia y responsables la autorizan.
- Destino y control de custodia/cuarentena, sin crear almacenes ficticios ni contar estos bienes como disponibles.
- Cómo afectan las devoluciones a dotación vigente, vida útil y reposición. Hasta aprobarlo, no recalcular fechas ni reemplazar las reglas existentes.
- Reversión/corrección de una devolución, interacción con una entrega anulada, documentación y autorización para disposición final.
- Diseño persistente y migración aditiva, política de permisos y operación posterior de reintegro si llega a autorizarse. Requieren revisión antes de programar.

## Pruebas requeridas para la implementación futura

Dos devoluciones concurrentes no superan la cantidad entregada; reintento idempotente; rechazo de entrega/trabajador/producto/empresa incompatibles; permisos y módulo opcional; devolución parcial y acumulada; auditoría e inspección; stock disponible y FIFO histórico idénticos antes/después del registro. El reintegro solo tendrá pruebas positivas después de aprobar su política. Todas estas pruebas están NOT_RUN porque esta funcionalidad no se implementó.

El cierre debe informar EPP_DELIVERY según la prueba actual, HSE_OPTIONAL_MODULE=PARTIAL mientras la devolución requerida no esté implementada, y los cuatro indicadores anteriores. Este pendiente no impide probar ni cerrar los procesos independientes de compras, inventario y entregas GRE sintéticas.
