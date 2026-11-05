from sqlalchemy.orm import Session
from sqlalchemy import or_, select

from app.models.auditoria import Auditoria
from app.services.proyecto_scope import contexto_sesion_verificado, contexto_operativo_verificado, _fronteras


def criterio_auditoria_visible(db: Session):
    """Independent audit capability intersects current company/resource scope."""
    actor = contexto_sesion_verificado(db, permiso_codigo='auditoria.ver')
    company = Auditoria.tenant_id == actor.tenant_id
    if actor.rol == 'ADMIN':
        return company
    models, criteria = _fronteras(actor.tenant_id, actor.id, actor.rol)
    entities = {
        'MOVIMIENTO': 'movimientos', 'PROYECTO': 'proyectos', 'USUARIO_PROYECTO': 'proyectos',
        'REQUERIMIENTO': 'requerimientos', 'ORDEN_COMPRA': 'ordenes_compra', 'COTIZACION': 'cotizaciones',
        'COTIZACION_ARCHIVO': 'cotizacion_archivos', 'EXPEDIENTE_COMPRA': 'expedientes_compra',
        'DOCUMENTO_COMPRA': 'documentos_compra', 'MOVIMIENTO_FINANCIERO': 'movimientos_financieros',
        'MOVIMIENTO_FINANCIERO_ARCHIVO': 'movimiento_financiero_archivos',
        'OPERACION_PENDIENTE_INVENTARIO': 'operaciones_pendientes_inventario',
        'PROVEEDOR': 'proveedores', 'PRODUCTO': 'productos', 'CARGO': 'cargos', 'TRABAJADOR': 'trabajadores',
        'TIPO_EPP': 'tipos_epp', 'PRODUCTO_EPP': 'productos_epp', 'MATRIZ_EPP': 'matrices_epp',
        'MATRIZ_EPP_DETALLE': 'matriz_epp_detalles', 'ACTIVO_HSE': 'activos_hse',
        'CHECKLIST_HSE': 'checklists_hse', 'CHECKLIST_HSE_ITEM': 'checklist_hse_items',
        'INSPECCION_HSE': 'inspecciones_hse', 'REPOSICION_HSE': 'reposiciones_hse',
        'ENTREGA_EPP': 'entregas_epp', 'MAAR': 'maar_reportes', 'MAAR_EVIDENCIA': 'maar_evidencias',
    }
    return company & or_(*[
        (Auditoria.entidad == entity) & Auditoria.entidad_id.in_(
            select(models[table].__table__.c.id).where(criteria[table]))
        for entity, table in entities.items() if table in criteria
    ])


def registrar_auditoria(
    db: Session,
    *,
    usuario_id: int | None,
    accion: str,
    entidad: str,
    entidad_id: int | None = None,
    detalle: str | None = None,
) -> Auditoria:
    """
    Registra una acción en la tabla auditoria.

    Este servicio NO realiza commit.
    La auditoría participa en la misma transacción
    de la operación principal.
    """

    processor = contexto_sesion_verificado(db)
    actor = (contexto_operativo_verificado(db, usuario_id)
             if usuario_id is not None else processor)
    accion_limpia = accion.strip().upper()
    entidad_limpia = entidad.strip().upper()

    if not accion_limpia:
        raise ValueError(
            "La acción de auditoría no puede estar vacía."
        )

    if not entidad_limpia:
        raise ValueError(
            "La entidad de auditoría no puede estar vacía."
        )

    detalle_limpio = None

    if detalle is not None:
        detalle_limpio = detalle.strip()

        if not detalle_limpio:
            detalle_limpio = None

    registro = Auditoria(
        tenant_id=actor.tenant_id,
        usuario_id=usuario_id,
        accion=accion_limpia,
        entidad=entidad_limpia,
        entidad_id=entidad_id,
        detalle=detalle_limpio,
    )

    db.add(registro)

    # Necesitamos el ID sin hacer commit.
    db.flush()

    return registro
