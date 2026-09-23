from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.orden_compra import (
    OrdenCompra,
    OrdenCompraDetalle,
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
    OrdenCompraProveedorListadoItem,
    OrdenCompraProveedorListadoRespuesta,
    OrdenCompraProveedorRespuesta,
    OrdenCompraProveedorVistaRespuesta,
)
from app.services.auditoria import registrar_auditoria
from app.services.cotizacion import _crear_evento
from app.services.orden_compra import _respuesta
from app.services.orden_compra_pdf import (
    construir_pdf_orden_compra,
)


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


def listar_ordenes_proveedor(
    db: Session,
    *,
    usuario: Usuario,
) -> OrdenCompraProveedorListadoRespuesta:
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

    return OrdenCompraProveedorRespuesta(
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

    if orden.visto_proveedor_en is None:
        ahora = datetime.now(
            timezone.utc
        )
        orden.visto_proveedor_en = ahora

        if orden.estado == "ENVIADA_PROVEEDOR":
            orden.estado = "VISTA_PROVEEDOR"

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

        db.flush()
    else:
        ahora = orden.visto_proveedor_en

    return OrdenCompraProveedorVistaRespuesta(
        orden_compra_id=orden.id,
        codigo=orden.codigo,
        estado_anterior=anterior,
        estado_nuevo=orden.estado,
        visto_proveedor_en=ahora,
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
        respuesta_interna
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
