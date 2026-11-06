from app.services.empresa_compradora import perfil_pdf, snapshot_respuesta
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.orden_compra import (
    OrdenCompra,
    OrdenCompraDetalle,
)
from app.models.orden_compra_respuesta_proveedor import (
    OrdenCompraRespuestaProveedor,
)
from app.models.requerimiento import (
    Requerimiento,
)
from app.models.usuario import Usuario
from app.schemas.orden_compra import (
    OrdenCompraDatosPdf,
    OrdenCompraDetalleRespuesta,
)
from app.schemas.portal_proveedor import (
    OrdenCompraProveedorAccionRespuesta,
    OrdenCompraProveedorListadoItem,
    OrdenCompraProveedorListadoRespuesta,
    OrdenCompraProveedorRespuesta,
    OrdenCompraProveedorRespuestaCrear,
    OrdenCompraProveedorVistaRespuesta,
    RespuestaProveedorResumen,
)
from app.services.auditoria import registrar_auditoria
from app.services.cotizacion import _crear_evento
from app.services.orden_compra import _respuesta
from app.services.orden_compra_pdf import (
    construir_pdf_orden_compra,
    perfil_empresa_documental,
)


ESTADO_POR_ACCION = {
    "ACEPTAR": "ACEPTADA_PROVEEDOR",
    "OBSERVAR": "OBSERVADA_PROVEEDOR",
    "RECHAZAR": "RECHAZADA_PROVEEDOR",
}

EVENTO_POR_ACCION = {
    "ACEPTAR": "ORDEN_COMPRA_ACEPTADA_PROVEEDOR",
    "OBSERVAR": "ORDEN_COMPRA_OBSERVADA_PROVEEDOR",
    "RECHAZAR": "ORDEN_COMPRA_RECHAZADA_PROVEEDOR",
}

AUDITORIA_POR_ACCION = {
    "ACEPTAR": "ACEPTAR_ORDEN_COMPRA_PROVEEDOR",
    "OBSERVAR": "OBSERVAR_ORDEN_COMPRA_PROVEEDOR",
    "RECHAZAR": "RECHAZAR_ORDEN_COMPRA_PROVEEDOR",
}


def _validar_usuario_proveedor(
    usuario: Usuario,
) -> int:
    if usuario.rol != "PROVEEDOR":
        raise HTTPException(
            status_code=403,
            detail=(
                "El acceso esta reservado "
                "al portal de proveedores."
            ),
        )

    if usuario.proveedor_id is None:
        raise HTTPException(
            status_code=403,
            detail=(
                "El usuario proveedor no tiene "
                "un proveedor asociado."
            ),
        )

    return usuario.proveedor_id


def _orden_visible_proveedor(
    db: Session,
    *,
    orden_compra_id: int,
    usuario: Usuario,
    bloquear: bool = False,
) -> OrdenCompra:
    from app.services.proyecto_scope import contexto_operativo_verificado
    usuario=contexto_operativo_verificado(db,usuario.id,'PROVEEDOR',permiso_codigo='__supplier_portal__')
    proveedor_id = _validar_usuario_proveedor(
        usuario
    )

    stmt = select(OrdenCompra).where(
        OrdenCompra.id == orden_compra_id,
        OrdenCompra.proveedor_id == proveedor_id,
        OrdenCompra.es_actual.is_(True),
        OrdenCompra.enviado_proveedor_en.is_not(
            None
        ),
    )

    if bloquear:
        stmt = stmt.with_for_update()

    orden = db.scalar(stmt)

    if orden is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "Orden de compra no encontrada."
            ),
        )

    return orden


def _obtener_requerimiento_orden(
    db: Session,
    orden: OrdenCompra,
) -> Requerimiento:
    requerimiento = db.get(
        Requerimiento,
        orden.requerimiento_id,
    )

    if requerimiento is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El requerimiento asociado "
                "ya no existe."
            ),
        )

    return requerimiento


def _marcar_vista_si_falta(
    db: Session,
    *,
    orden: OrdenCompra,
    usuario: Usuario,
) -> datetime:
    if orden.visto_proveedor_en is not None:
        return orden.visto_proveedor_en

    ahora = datetime.now(
        timezone.utc
    )

    orden.visto_proveedor_en = ahora

    if orden.estado == "ENVIADA_PROVEEDOR":
        orden.estado = "VISTA_PROVEEDOR"

    requerimiento = _obtener_requerimiento_orden(
        db,
        orden,
    )

    _crear_evento(
        db,
        requerimiento_id=requerimiento.id,
        tipo_evento=(
            "ORDEN_COMPRA_VISTA_PROVEEDOR"
        ),
        usuario_id=usuario.id,
        estado_anterior=(
            requerimiento.estado_actual
        ),
        estado_nuevo=(
            requerimiento.estado_actual
        ),
        comentario=(
            f"Proveedor visualizo "
            f"{orden.codigo} v{orden.version}."
        ),
        entidad_tipo="ORDEN_COMPRA",
        entidad_id=orden.id,
    )

    registrar_auditoria(
        db=db,
        usuario_id=usuario.id,
        accion="VER_ORDEN_COMPRA_PROVEEDOR",
        entidad="ORDEN_COMPRA",
        entidad_id=orden.id,
        detalle=(
            f"Proveedor asociado al usuario "
            f"{usuario.username} visualizo "
            f"{orden.codigo} v{orden.version}."
        ),
    )

    return ahora


def _respuesta_registrada(
    db: Session,
    orden_compra_id: int,
) -> OrdenCompraRespuestaProveedor | None:
    return db.scalar(
        select(
            OrdenCompraRespuestaProveedor
        ).where(
            OrdenCompraRespuestaProveedor.orden_compra_id
            == orden_compra_id
        )
    )


def listar_ordenes_proveedor(
    db: Session,
    *,
    usuario: Usuario,
) -> OrdenCompraProveedorListadoRespuesta:
    from app.services.proyecto_scope import contexto_operativo_verificado
    usuario=contexto_operativo_verificado(db,usuario.id,'PROVEEDOR',permiso_codigo='__supplier_portal__')
    proveedor_id = _validar_usuario_proveedor(
        usuario
    )

    ordenes = db.scalars(
        select(OrdenCompra)
        .where(
            OrdenCompra.proveedor_id
            == proveedor_id,
            OrdenCompra.es_actual.is_(True),
            OrdenCompra.enviado_proveedor_en.is_not(
                None
            ),
        )
        .order_by(
            OrdenCompra.fecha_emision.desc(),
            OrdenCompra.id.desc(),
        )
    ).all()

    return OrdenCompraProveedorListadoRespuesta(
        total=len(ordenes),
        items=[
            OrdenCompraProveedorListadoItem(
                id=orden.id,
                codigo=orden.codigo,
                version=orden.version,
                fecha_emision=orden.fecha_emision,
                moneda=orden.moneda,
                proyecto=(
                    orden.proyecto_nombre_snapshot
                ),
                total=orden.total,
                estado=orden.estado,
                enviado_proveedor_en=(
                    orden.enviado_proveedor_en
                ),
                visto_proveedor_en=(
                    orden.visto_proveedor_en
                ),
            )
            for orden in ordenes
        ],
    )


def obtener_orden_proveedor(
    db: Session,
    *,
    orden_compra_id: int,
    usuario: Usuario,
) -> OrdenCompraProveedorRespuesta:
    orden = _orden_visible_proveedor(
        db,
        orden_compra_id=orden_compra_id,
        usuario=usuario,
    )

    detalles = db.scalars(
        select(OrdenCompraDetalle)
        .where(
            OrdenCompraDetalle.orden_compra_id
            == orden.id
        )
        .order_by(
            OrdenCompraDetalle.item_numero,
            OrdenCompraDetalle.id,
        )
    ).all()

    respuesta = _respuesta_registrada(
        db,
        orden.id,
    )

    return OrdenCompraProveedorRespuesta(
        empresa_compradora=snapshot_respuesta(orden),
        id=orden.id,
        codigo=orden.codigo,
        version=orden.version,
        fecha_emision=orden.fecha_emision,
        moneda=orden.moneda,
        proveedor=(
            orden.proveedor_razon_social_snapshot
        ),
        proveedor_ruc=(
            orden.proveedor_ruc_snapshot
        ),
        cotizacion_numero=(
            orden.cotizacion_numero_snapshot
        ),
        proyecto=(
            orden.proyecto_nombre_snapshot
        ),
        subtotal=orden.subtotal,
        igv_porcentaje=orden.igv_porcentaje,
        igv_monto=orden.igv_monto,
        total=orden.total,
        estado=orden.estado,
        datos_pdf=(
            OrdenCompraDatosPdf.model_validate(
                orden.datos_pdf or {}
            )
        ),
        condiciones_generales=(
            orden.condiciones_generales
        ),
        condiciones_pago=(
            orden.condiciones_pago
        ),
        plazo_entrega=orden.plazo_entrega,
        garantia=orden.garantia,
        lugar_entrega=orden.lugar_entrega,
        observacion=orden.observacion,
        enviado_proveedor_en=(
            orden.enviado_proveedor_en
        ),
        visto_proveedor_en=(
            orden.visto_proveedor_en
        ),
        respuesta_proveedor=(
            RespuestaProveedorResumen(
                id=respuesta.id,
                tipo=respuesta.tipo,
                comentario=respuesta.comentario,
                propuesta=respuesta.propuesta,
                creado_en=respuesta.creado_en,
            )
            if respuesta is not None
            else None
        ),
        detalles=[
            OrdenCompraDetalleRespuesta(
                id=item.id,
                cotizacion_detalle_id=(
                    item.cotizacion_detalle_id
                ),
                producto_id=item.producto_id,
                item_numero=item.item_numero,
                descripcion=(
                    item.descripcion_snapshot
                ),
                unidad=item.unidad_snapshot,
                cantidad_cotizada=(
                    item.cantidad_cotizada_snapshot
                ),
                cantidad_ordenada=item.cantidad,
                precio_unitario=(
                    item.precio_unitario
                ),
                subtotal=item.subtotal,
            )
            for item in detalles
        ],
    )


def marcar_orden_vista_proveedor(
    db: Session,
    *,
    orden_compra_id: int,
    usuario: Usuario,
) -> OrdenCompraProveedorVistaRespuesta:
    orden = _orden_visible_proveedor(
        db,
        orden_compra_id=orden_compra_id,
        usuario=usuario,
        bloquear=True,
    )

    anterior = orden.estado

    visto_en = _marcar_vista_si_falta(
        db,
        orden=orden,
        usuario=usuario,
    )

    db.flush()

    return OrdenCompraProveedorVistaRespuesta(
        orden_compra_id=orden.id,
        codigo=orden.codigo,
        estado_anterior=anterior,
        estado_nuevo=orden.estado,
        visto_proveedor_en=visto_en,
    )


def responder_orden_proveedor(
    db: Session,
    *,
    orden_compra_id: int,
    datos: OrdenCompraProveedorRespuestaCrear,
    usuario: Usuario,
) -> OrdenCompraProveedorAccionRespuesta:
    orden = _orden_visible_proveedor(
        db,
        orden_compra_id=orden_compra_id,
        usuario=usuario,
        bloquear=True,
    )

    if orden.estado not in {
        "ENVIADA_PROVEEDOR",
        "VISTA_PROVEEDOR",
    }:
        raise HTTPException(
            status_code=409,
            detail=(
                "La orden ya no esta pendiente "
                "de respuesta del proveedor."
            ),
        )

    existente = _respuesta_registrada(
        db,
        orden.id,
    )

    if existente is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Esta version de la orden ya tiene "
                "una respuesta del proveedor."
            ),
        )

    _marcar_vista_si_falta(
        db,
        orden=orden,
        usuario=usuario,
    )

    estado_anterior = orden.estado
    estado_nuevo = ESTADO_POR_ACCION[
        datos.accion
    ]

    respuesta = OrdenCompraRespuestaProveedor(
        orden_compra_id=orden.id,
        proveedor_id=orden.proveedor_id,
        usuario_id=usuario.id,
        tipo=datos.accion,
        comentario=datos.comentario,
        propuesta=datos.propuesta,
    )

    db.add(respuesta)

    orden.estado = estado_nuevo

    requerimiento = _obtener_requerimiento_orden(
        db,
        orden,
    )

    _crear_evento(
        db,
        requerimiento_id=requerimiento.id,
        tipo_evento=EVENTO_POR_ACCION[
            datos.accion
        ],
        usuario_id=usuario.id,
        estado_anterior=(
            requerimiento.estado_actual
        ),
        estado_nuevo=(
            requerimiento.estado_actual
        ),
        comentario=(
            datos.comentario
            or (
                f"Proveedor {datos.accion.lower()} "
                f"{orden.codigo} v{orden.version}."
            )
        ),
        entidad_tipo="ORDEN_COMPRA",
        entidad_id=orden.id,
    )

    registrar_auditoria(
        db=db,
        usuario_id=usuario.id,
        accion=AUDITORIA_POR_ACCION[
            datos.accion
        ],
        entidad="ORDEN_COMPRA",
        entidad_id=orden.id,
        detalle=(
            f"Proveedor {datos.accion.lower()} "
            f"{orden.codigo} v{orden.version}. "
            f"Estado {estado_anterior} "
            f"-> {estado_nuevo}."
        ),
    )

    db.flush()

    return OrdenCompraProveedorAccionRespuesta(
        respuesta_id=respuesta.id,
        orden_compra_id=orden.id,
        codigo=orden.codigo,
        accion=respuesta.tipo,
        estado_anterior=estado_anterior,
        estado_nuevo=estado_nuevo,
        comentario=respuesta.comentario,
        propuesta=respuesta.propuesta,
        creado_en=respuesta.creado_en,
    )


def generar_pdf_orden_proveedor(
    db: Session,
    *,
    orden_compra_id: int,
    usuario: Usuario,
) -> tuple[
    bytes,
    str,
]:
    orden = _orden_visible_proveedor(
        db,
        orden_compra_id=orden_compra_id,
        usuario=usuario,
    )

    respuesta_interna = _respuesta(
        db,
        orden,
    )

    contenido = construir_pdf_orden_compra(
        respuesta_interna, empresa=perfil_pdf(respuesta_interna)
    )

    base = "".join(
        caracter
        if (
            caracter.isalnum()
            or caracter in {
                "-",
                "_",
            }
        )
        else "_"
        for caracter in orden.codigo
    ).strip("_")

    if not base:
        base = "orden_compra"

    return (
        contenido,
        f"{base}.pdf",
    )
