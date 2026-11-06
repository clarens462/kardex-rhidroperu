from app.services.empresa_compradora import elegir_compradora, snapshot_respuesta, SNAPSHOTS
from app.services.proyecto_scope import contexto_operativo_verificado, contexto_sesion_verificado
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.orden_compra import (
    OrdenCompra,
    OrdenCompraDetalle,
)
from app.models.orden_compra_respuesta_proveedor import (
    OrdenCompraRespuestaProveedor,
)
from app.models.producto import Producto
from app.models.proveedor import Proveedor
from app.models.proyecto import Proyecto
from app.models.requerimiento import (
    Cotizacion,
    CotizacionDetalle,
    Requerimiento,
    RequerimientoDetalle,
)
from app.schemas.orden_compra import (
    OrdenCompraCrear,
    OrdenCompraDatosPdf,
    OrdenCompraDetalleRespuesta,
    OrdenCompraListadoRespuesta,
    OrdenCompraRespuesta,
    OrdenCompraRespuestaProveedorInterna,
    OrdenCompraVersionCrear,
)
from app.services.auditoria import registrar_auditoria
from app.services.cantidades import validar_cantidad_por_unidad
from app.services.cotizacion import _crear_evento
from app.services.almacen_operativo import ROLES_HSE, almacen_por_rol, codigo_rol, filtro_roles, rol_almacen, rol_de_codigo


ROLES_GESTION = {"ADMIN", "ALMACEN", "HSE"}
ROLES_LECTURA = {
    "ADMIN",
    "ALMACEN",
    "HSE",
    "CONTABILIDAD",
    "CONSULTA",
}


def _centimos(valor: Decimal) -> Decimal:
    return Decimal(valor).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )


def _texto(valor: str | None) -> str | None:
    if valor is None:
        return None
    limpio = valor.strip()
    return limpio or None


def _validar_visibilidad(
    *,
    requerimiento: Requerimiento,
    almacen: Almacen,
    usuario_id: int,
    usuario_rol: str,
    escritura: bool,
) -> None:
    rol = usuario_rol.strip().upper()
    permitidos = (
        ROLES_GESTION
        if escritura
        else ROLES_LECTURA
    )

    if rol not in permitidos:
        raise HTTPException(
            status_code=403,
            detail=(
                "No tiene permiso para gestionar "
                "ordenes de compra."
            ),
        )

    if rol in {"ADMIN", "CONTABILIDAD"}:
        return

    codigo = almacen.codigo.strip().upper()

    if rol == "ALMACEN" and rol_almacen(almacen) == "PRINCIPAL":
        return

    if rol == "HSE" and rol_almacen(almacen) in ROLES_HSE:
        return

    if (
        rol == "CONSULTA"
        and requerimiento.solicitante_usuario_id
        == usuario_id
    ):
        return

    raise HTTPException(
        status_code=403,
        detail=(
            "No tiene permiso para acceder "
            "a esta orden de compra."
        ),
    )


def _contexto(
    db: Session,
    *,
    cotizacion_id: int,
    usuario_id: int,
    usuario_rol: str,
    escritura: bool,
    bloquear: bool,
):
    stmt = select(Cotizacion).where(
        Cotizacion.id == cotizacion_id
    )
    if bloquear:
        stmt = stmt.with_for_update()

    cotizacion = db.scalar(stmt)

    if cotizacion is None:
        raise HTTPException(
            status_code=404,
            detail="Cotizacion no encontrada.",
        )

    stmt = select(Requerimiento).where(
        Requerimiento.id
        == cotizacion.requerimiento_id
    )
    if bloquear:
        stmt = stmt.with_for_update()

    requerimiento = db.scalar(stmt)

    if requerimiento is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El requerimiento asociado "
                "ya no existe."
            ),
        )

    almacen = db.get(
        Almacen,
        requerimiento.almacen_destino_id,
    )
    proveedor = db.get(
        Proveedor,
        cotizacion.proveedor_id,
    )
    proyecto = (
        db.get(
            Proyecto,
            requerimiento.proyecto_id,
        )
        if requerimiento.proyecto_id
        is not None
        else None
    )

    if almacen is None or proveedor is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "La cotizacion tiene referencias "
                "incompletas."
            ),
        )

    _validar_visibilidad(
        requerimiento=requerimiento,
        almacen=almacen,
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
        escritura=escritura,
    )

    return (
        cotizacion,
        requerimiento,
        almacen,
        proveedor,
        proyecto,
    )


def _generar_codigo(
    db: Session,
    *,
    anio: int,
    mes: int,
) -> tuple[str, int]:
    actor = contexto_sesion_verificado(db)
    from app.models.authorization import Tenant
    import re
    issuer = db.get(Tenant, actor.tenant_id)
    if issuer is None or not re.fullmatch(r'[A-Z0-9_-]{1,25}',issuer.codigo):
        raise HTTPException(status_code=503,detail='Codigo empresarial para OC no configurado.')
    llave = (
        (anio * 100 + mes)
        * 1000
        + 361
    )

    db.execute(
        text(
            "SELECT pg_advisory_xact_lock(:llave)"
        ),
        {"llave": llave},
    )

    maximo = (
        db.scalar(
            select(
                func.max(
                    OrdenCompra.__table__.c.correlativo
                )
            ).where(
                OrdenCompra.__table__.c.tenant_id == actor.tenant_id,
                OrdenCompra.__table__.c.anio == anio,
                OrdenCompra.__table__.c.mes == mes,
            )
        )
        or 0
    )

    correlativo = int(maximo) + 1

    return (
        (
            f"{issuer.codigo} OC-OP"
            f"{correlativo:02d}-"
            f"{mes:02d}-{anio}"
        ),
        correlativo,
    )


def _respuesta(
    db: Session,
    orden: OrdenCompra,
) -> OrdenCompraRespuesta:
    requerimiento = db.get(
        Requerimiento,
        orden.requerimiento_id,
    )
    almacen = db.get(
        Almacen,
        orden.almacen_destino_id,
    )

    if requerimiento is None or almacen is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "La orden tiene referencias "
                "incompletas."
            ),
        )

    respuesta_proveedor = db.scalar(
        select(
            OrdenCompraRespuestaProveedor
        ).where(
            OrdenCompraRespuestaProveedor
            .orden_compra_id
            == orden.id
        )
    )

    detalles = db.scalars(
        select(OrdenCompraDetalle)
        .where(
            OrdenCompraDetalle.orden_compra_id
            == orden.id
        )
        .order_by(
            OrdenCompraDetalle.item_numero
        )
    ).all()

    return OrdenCompraRespuesta(
        empresa_compradora=snapshot_respuesta(orden),
        id=orden.id,
        codigo=orden.codigo,
        version=orden.version,
        es_actual=orden.es_actual,
        orden_origen_id=orden.orden_origen_id,
        requerimiento_id=orden.requerimiento_id,
        requerimiento_codigo=requerimiento.codigo,
        cotizacion_id=orden.cotizacion_id,
        cotizacion_numero=(
            orden.cotizacion_numero_snapshot
        ),
        proveedor_id=orden.proveedor_id,
        proveedor=(
            orden.proveedor_razon_social_snapshot
        ),
        proveedor_ruc=(
            orden.proveedor_ruc_snapshot
        ),
        proyecto_id=orden.proyecto_id,
        proyecto=(
            orden.proyecto_nombre_snapshot
        ),
        almacen_destino_id=(
            orden.almacen_destino_id
        ),
        almacen_destino_codigo=almacen.codigo,
        fecha_emision=orden.fecha_emision,
        moneda=orden.moneda,
        subtotal=orden.subtotal,
        igv_porcentaje=orden.igv_porcentaje,
        igv_monto=orden.igv_monto,
        total=orden.total,
        estado=orden.estado,
        datos_pdf=OrdenCompraDatosPdf.model_validate(
            orden.datos_pdf or {}
        ),
        condiciones_generales=(
            orden.condiciones_generales
        ),
        condiciones_pago=orden.condiciones_pago,
        plazo_entrega=orden.plazo_entrega,
        garantia=orden.garantia,
        lugar_entrega=orden.lugar_entrega,
        observacion=orden.observacion,
        respuesta_proveedor=(
            OrdenCompraRespuestaProveedorInterna(
                tipo=respuesta_proveedor.tipo,
                comentario=(
                    respuesta_proveedor.comentario
                ),
                propuesta=(
                    respuesta_proveedor.propuesta
                ),
                creado_en=(
                    respuesta_proveedor.creado_en
                ),
            )
            if respuesta_proveedor is not None
            else None
        ),
        creado_por_id=orden.creado_por_id,
        creado_en=orden.creado_en,
        actualizado_en=orden.actualizado_en,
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


def crear_orden_compra_desde_cotizacion(
    db: Session,
    *,
    cotizacion_id: int,
    datos: OrdenCompraCrear,
    usuario_id: int,
    usuario_rol: str,
) -> OrdenCompraRespuesta:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='cotizaciones.orden_compra.crear')
    compradora = elegir_compradora(db, datos.empresa_compradora_id)
    (
        cotizacion,
        requerimiento,
        almacen,
        proveedor,
        proyecto,
    ) = _contexto(
        db,
        cotizacion_id=cotizacion_id,
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
        escritura=True,
        bloquear=True,
    )

    if cotizacion.estado != "APROBADA_PAGO":
        raise HTTPException(
            status_code=409,
            detail=(
                "La cotizacion debe estar "
                "APROBADA_PAGO."
            ),
        )

    if requerimiento.estado_actual != "APROBADO_PAGO":
        raise HTTPException(
            status_code=409,
            detail=(
                "El requerimiento debe estar "
                "APROBADO_PAGO."
            ),
        )

    existente = db.scalar(
        select(OrdenCompra.id)
        .where(
            OrdenCompra.cotizacion_id
            == cotizacion.id
        )
        .limit(1)
    )

    if existente is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "La cotizacion ya tiene una "
                "orden de compra."
            ),
        )

    ids = [
        item.cotizacion_detalle_id
        for item in datos.detalles
    ]

    if len(ids) != len(set(ids)):
        raise HTTPException(
            status_code=422,
            detail=(
                "No puede repetir un item "
                "de la cotizacion."
            ),
        )

    filas = db.execute(
        select(
            CotizacionDetalle,
            RequerimientoDetalle,
            Producto,
        )
        .select_from(CotizacionDetalle)
        .join(
            RequerimientoDetalle,
            RequerimientoDetalle.id
            == CotizacionDetalle
            .requerimiento_detalle_id,
        )
        .join(
            Producto,
            Producto.id
            == RequerimientoDetalle.producto_id,
        )
        .where(
            CotizacionDetalle.cotizacion_id
            == cotizacion.id,
            CotizacionDetalle.id.in_(ids),
        )
        .with_for_update()
    ).all()

    por_id = {
        cot_det.id: (
            cot_det,
            req_det,
            producto,
        )
        for cot_det, req_det, producto in filas
    }

    if any(
        item_id not in por_id
        for item_id in ids
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                "Uno o mas items no pertenecen "
                "a la cotizacion."
            ),
        )

    preparados = []
    subtotal = Decimal("0.00")

    for numero, entrada in enumerate(
        datos.detalles,
        start=1,
    ):
        cot_det, req_det, producto = por_id[
            entrada.cotizacion_detalle_id
        ]

        cantidad = validar_cantidad_por_unidad(
            entrada.cantidad,
            req_det.unidad_snapshot,
            codigo=producto.codigo,
        )

        if cantidad > cot_det.cantidad:
            raise HTTPException(
                status_code=422,
                detail=(
                    "La cantidad de la orden "
                    "no puede superar la cotizada."
                ),
            )

        precio = Decimal(
            cot_det.precio_unitario
        )
        importe = _centimos(
            cantidad * precio
        )
        descripcion = (
            _texto(entrada.descripcion)
            or req_det.descripcion_snapshot
        )

        preparados.append(
            (
                numero,
                cot_det,
                req_det,
                descripcion,
                cantidad,
                precio,
                importe,
            )
        )
        subtotal += importe

    subtotal = _centimos(subtotal)

    if subtotal <= Decimal("0.00"):
        raise HTTPException(
            status_code=422,
            detail=(
                "El subtotal de la orden "
                "debe ser mayor a cero."
            ),
        )

    igv_porcentaje = Decimal(
        datos.igv_porcentaje
    )
    igv_monto = _centimos(
        subtotal
        * igv_porcentaje
        / Decimal("100")
    )
    total = _centimos(
        subtotal + igv_monto
    )

    codigo, correlativo = _generar_codigo(
        db,
        anio=datos.fecha_emision.year,
        mes=datos.fecha_emision.month,
    )

    orden = OrdenCompra(
        **compradora,
        codigo=codigo,
        anio=datos.fecha_emision.year,
        mes=datos.fecha_emision.month,
        correlativo=correlativo,
        version=1,
        es_actual=True,
        orden_origen_id=None,
        requerimiento_id=requerimiento.id,
        cotizacion_id=cotizacion.id,
        proveedor_id=proveedor.id,
        proyecto_id=requerimiento.proyecto_id,
        almacen_destino_id=almacen.id,
        fecha_emision=datos.fecha_emision,
        moneda=cotizacion.moneda,
        proveedor_razon_social_snapshot=(
            proveedor.razon_social
        ),
        proveedor_ruc_snapshot=proveedor.ruc,
        cotizacion_numero_snapshot=(
            cotizacion.numero
        ),
        proyecto_nombre_snapshot=(
            proyecto.nombre
            if proyecto is not None
            else requerimiento.obra_frente
        ),
        datos_pdf=datos.datos_pdf.model_dump(
            mode="json"
        ),
        subtotal=subtotal,
        igv_porcentaje=igv_porcentaje,
        igv_monto=igv_monto,
        total=total,
        condiciones_generales=_texto(
            datos.condiciones_generales
        ),
        condiciones_pago=_texto(
            datos.condiciones_pago
        ),
        plazo_entrega=_texto(
            datos.plazo_entrega
        ),
        garantia=_texto(
            datos.garantia
        ),
        lugar_entrega=_texto(
            datos.lugar_entrega
        ),
        observacion=_texto(
            datos.observacion
        ),
        estado="BORRADOR",
        creado_por_id=usuario_id,
    )

    db.add(orden)
    db.flush()

    for (
        numero,
        cot_det,
        req_det,
        descripcion,
        cantidad,
        precio,
        importe,
    ) in preparados:
        db.add(
            OrdenCompraDetalle(
                orden_compra_id=orden.id,
                cotizacion_detalle_id=(
                    cot_det.id
                ),
                producto_id=req_det.producto_id,
                item_numero=numero,
                descripcion_snapshot=descripcion,
                unidad_snapshot=(
                    req_det.unidad_snapshot
                ),
                cantidad_cotizada_snapshot=(
                    cot_det.cantidad
                ),
                cantidad=cantidad,
                precio_unitario=precio,
                subtotal=importe,
            )
        )

    db.flush()

    _crear_evento(
        db,
        requerimiento_id=requerimiento.id,
        tipo_evento="ORDEN_COMPRA_CREADA",
        usuario_id=usuario_id,
        estado_anterior=(
            requerimiento.estado_actual
        ),
        estado_nuevo=(
            requerimiento.estado_actual
        ),
        comentario=(
            f"Orden {orden.codigo} v1 creada. "
            f"Subtotal {orden.moneda} "
            f"{orden.subtotal}; IGV "
            f"{orden.igv_porcentaje}% "
            f"{orden.igv_monto}; total "
            f"{orden.total}."
        ),
        entidad_tipo="ORDEN_COMPRA",
        entidad_id=orden.id,
    )

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="CREAR_ORDEN_COMPRA",
        entidad="ORDEN_COMPRA",
        entidad_id=orden.id,
        detalle=(
            f"{requerimiento.codigo}: "
            f"{orden.codigo}; cotizacion "
            f"{cotizacion.id}; "
            f"{len(preparados)} item(s); "
            f"total {orden.moneda} "
            f"{orden.total}."
        ),
    )

    db.flush()

    return _respuesta(db, orden)


def obtener_orden_compra(
    db: Session,
    *,
    orden_compra_id: int,
    usuario_id: int,
    usuario_rol: str,
) -> OrdenCompraRespuesta:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='ordenes_compra.ver')
    orden = db.get(
        OrdenCompra,
        orden_compra_id,
    )

    if orden is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "Orden de compra no encontrada."
            ),
        )

    requerimiento = db.get(
        Requerimiento,
        orden.requerimiento_id,
    )
    almacen = db.get(
        Almacen,
        orden.almacen_destino_id,
    )

    if requerimiento is None or almacen is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "La orden tiene referencias "
                "incompletas."
            ),
        )

    _validar_visibilidad(
        requerimiento=requerimiento,
        almacen=almacen,
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
        escritura=False,
    )

    return _respuesta(db, orden)


def listar_ordenes_cotizacion(
    db: Session,
    *,
    cotizacion_id: int,
    usuario_id: int,
    usuario_rol: str,
) -> OrdenCompraListadoRespuesta:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='cotizaciones.ordenes_compra.ver')
    _contexto(
        db,
        cotizacion_id=cotizacion_id,
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
        escritura=False,
        bloquear=False,
    )

    ordenes = db.scalars(
        select(OrdenCompra)
        .where(
            OrdenCompra.cotizacion_id
            == cotizacion_id
        )
        .order_by(
            OrdenCompra.version.desc(),
            OrdenCompra.id.desc(),
        )
    ).all()

    return OrdenCompraListadoRespuesta(
        total=len(ordenes),
        items=[
            _respuesta(db, item)
            for item in ordenes
        ],
    )

def _cargar_orden_para_accion(
    db: Session,
    *,
    orden_compra_id: int,
    usuario_id: int,
    usuario_rol: str,
    roles_permitidos: set[str],
) -> tuple[
    OrdenCompra,
    Requerimiento,
    Almacen,
]:
    rol = usuario_rol.strip().upper()

    if rol not in roles_permitidos:
        raise HTTPException(
            status_code=403,
            detail=(
                "No tiene permiso para realizar "
                "esta accion sobre la orden de compra."
            ),
        )

    orden = db.scalar(
        select(OrdenCompra)
        .where(
            OrdenCompra.id == orden_compra_id
        )
        .with_for_update()
    )

    if orden is None:
        raise HTTPException(
            status_code=404,
            detail="Orden de compra no encontrada.",
        )

    requerimiento = db.scalar(
        select(Requerimiento)
        .where(
            Requerimiento.id
            == orden.requerimiento_id
        )
        .with_for_update()
    )

    almacen = db.get(
        Almacen,
        orden.almacen_destino_id,
    )

    if requerimiento is None or almacen is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "La orden de compra tiene "
                "referencias incompletas."
            ),
        )

    if rol in {"ALMACEN", "HSE"}:
        _validar_visibilidad(
            requerimiento=requerimiento,
            almacen=almacen,
            usuario_id=usuario_id,
            usuario_rol=usuario_rol,
            escritura=True,
        )

    if not orden.es_actual:
        raise HTTPException(
            status_code=409,
            detail=(
                "Solo la version actual de la orden "
                "de compra puede cambiar de estado."
            ),
        )

    return (
        orden,
        requerimiento,
        almacen,
    )


def _registrar_cambio_estado_oc(
    db: Session,
    *,
    orden: OrdenCompra,
    requerimiento: Requerimiento,
    usuario_id: int,
    estado_anterior: str,
    estado_nuevo: str,
    tipo_evento: str,
    accion_auditoria: str,
    comentario: str | None,
) -> None:
    _crear_evento(
        db,
        requerimiento_id=requerimiento.id,
        tipo_evento=tipo_evento,
        usuario_id=usuario_id,
        estado_anterior=(
            requerimiento.estado_actual
        ),
        estado_nuevo=(
            requerimiento.estado_actual
        ),
        comentario=(
            comentario
            or (
                f"Orden {orden.codigo} v{orden.version}: "
                f"{estado_anterior} -> {estado_nuevo}."
            )
        ),
        entidad_tipo="ORDEN_COMPRA",
        entidad_id=orden.id,
    )

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion=accion_auditoria,
        entidad="ORDEN_COMPRA",
        entidad_id=orden.id,
        detalle=(
            f"{orden.codigo} v{orden.version}: "
            f"{estado_anterior} -> {estado_nuevo}. "
            f"Requerimiento {requerimiento.codigo}."
        ),
    )


def enviar_orden_compra_aprobacion(
    db: Session,
    *,
    orden_compra_id: int,
    comentario: str | None,
    usuario_id: int,
    usuario_rol: str,
):
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='ordenes_compra.enviar_aprobacion')
    from datetime import datetime, timezone
    from app.schemas.orden_compra import (
        OrdenCompraAccionRespuesta,
    )

    orden, requerimiento, _almacen = (
        _cargar_orden_para_accion(
            db,
            orden_compra_id=orden_compra_id,
            usuario_id=usuario_id,
            usuario_rol=usuario_rol,
            roles_permitidos={
                "ADMIN",
                "ALMACEN",
                "HSE",
            },
        )
    )

    if orden.estado != "BORRADOR":
        raise HTTPException(
            status_code=409,
            detail=(
                "Solo una orden BORRADOR puede "
                "enviarse a aprobacion."
            ),
        )

    anterior = orden.estado
    orden.estado = "PENDIENTE_APROBACION"
    ahora = datetime.now(timezone.utc)

    _registrar_cambio_estado_oc(
        db,
        orden=orden,
        requerimiento=requerimiento,
        usuario_id=usuario_id,
        estado_anterior=anterior,
        estado_nuevo=orden.estado,
        tipo_evento="ORDEN_COMPRA_ENVIADA_APROBACION",
        accion_auditoria="ENVIAR_ORDEN_COMPRA_APROBACION",
        comentario=_texto(comentario),
    )

    db.flush()

    return OrdenCompraAccionRespuesta(
        orden_compra_id=orden.id,
        codigo=orden.codigo,
        version=orden.version,
        estado_anterior=anterior,
        estado_nuevo=orden.estado,
        comentario=_texto(comentario),
        usuario_id=usuario_id,
        fecha=ahora,
    )


def aprobar_orden_compra(
    db: Session,
    *,
    orden_compra_id: int,
    comentario: str | None,
    usuario_id: int,
    usuario_rol: str,
):
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='ordenes_compra.aprobar')
    from datetime import datetime, timezone
    from app.schemas.orden_compra import (
        OrdenCompraAccionRespuesta,
    )

    orden, requerimiento, _almacen = (
        _cargar_orden_para_accion(
            db,
            orden_compra_id=orden_compra_id,
            usuario_id=usuario_id,
            usuario_rol=usuario_rol,
            roles_permitidos={
                "ADMIN",
                "CONTABILIDAD",
            },
        )
    )

    if orden.estado != "PENDIENTE_APROBACION":
        raise HTTPException(
            status_code=409,
            detail=(
                "La orden debe estar "
                "PENDIENTE_APROBACION."
            ),
        )

    anterior = orden.estado
    orden.estado = "APROBADA"
    ahora = datetime.now(timezone.utc)
    orden.aprobado_por_id = usuario_id
    orden.aprobado_en = ahora

    _registrar_cambio_estado_oc(
        db,
        orden=orden,
        requerimiento=requerimiento,
        usuario_id=usuario_id,
        estado_anterior=anterior,
        estado_nuevo=orden.estado,
        tipo_evento="ORDEN_COMPRA_APROBADA",
        accion_auditoria="APROBAR_ORDEN_COMPRA",
        comentario=_texto(comentario),
    )

    db.flush()

    return OrdenCompraAccionRespuesta(
        orden_compra_id=orden.id,
        codigo=orden.codigo,
        version=orden.version,
        estado_anterior=anterior,
        estado_nuevo=orden.estado,
        comentario=_texto(comentario),
        usuario_id=usuario_id,
        fecha=ahora,
    )


def enviar_orden_compra_proveedor(
    db: Session,
    *,
    orden_compra_id: int,
    comentario: str | None,
    usuario_id: int,
    usuario_rol: str,
):
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='ordenes_compra.enviar_proveedor')
    from datetime import datetime, timezone
    from app.schemas.orden_compra import (
        OrdenCompraAccionRespuesta,
    )

    orden, requerimiento, _almacen = (
        _cargar_orden_para_accion(
            db,
            orden_compra_id=orden_compra_id,
            usuario_id=usuario_id,
            usuario_rol=usuario_rol,
            roles_permitidos={
                "ADMIN",
                "ALMACEN",
                "HSE",
            },
        )
    )

    if orden.estado != "APROBADA":
        raise HTTPException(
            status_code=409,
            detail=(
                "Solo una orden APROBADA puede "
                "enviarse al proveedor."
            ),
        )

    anterior = orden.estado
    orden.estado = "ENVIADA_PROVEEDOR"
    ahora = datetime.now(timezone.utc)
    orden.enviado_proveedor_por_id = usuario_id
    orden.enviado_proveedor_en = ahora

    _registrar_cambio_estado_oc(
        db,
        orden=orden,
        requerimiento=requerimiento,
        usuario_id=usuario_id,
        estado_anterior=anterior,
        estado_nuevo=orden.estado,
        tipo_evento="ORDEN_COMPRA_ENVIADA_PROVEEDOR",
        accion_auditoria="ENVIAR_ORDEN_COMPRA_PROVEEDOR",
        comentario=_texto(comentario),
    )

    db.flush()

    return OrdenCompraAccionRespuesta(
        orden_compra_id=orden.id,
        codigo=orden.codigo,
        version=orden.version,
        estado_anterior=anterior,
        estado_nuevo=orden.estado,
        comentario=_texto(comentario),
        usuario_id=usuario_id,
        fecha=ahora,
    )

def registrar_aceptacion_interna_orden_compra(
    db: Session,
    *,
    orden_compra_id: int,
    comentario: str | None,
    usuario_id: int,
    usuario_rol: str,
):
    """Solo para quien no contrató el portal: un usuario deja constancia de la aceptación recibida por otro medio."""
    usuario = contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='ordenes_compra.aprobar')
    from datetime import datetime, timezone
    from app.schemas.orden_compra import OrdenCompraAccionRespuesta
    from app.services.proyecto_scope import modulo_contratado

    orden, requerimiento, _almacen = _cargar_orden_para_accion(
        db,
        orden_compra_id=orden_compra_id,
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
        roles_permitidos={"ADMIN", "CONTABILIDAD"},
    )
    if modulo_contratado(db, usuario.tenant_id, 'portal_proveedores'):
        raise HTTPException(status_code=409, detail="La aceptación la registra el proveedor desde su portal.")
    if orden.estado != "ENVIADA_PROVEEDOR":
        raise HTTPException(status_code=409, detail="Solo una orden enviada al proveedor puede registrar su aceptación.")
    if len(_texto(comentario) or '') < 5:
        raise HTTPException(status_code=422, detail="Indica cómo aceptó el proveedor (correo, llamada, documento).")

    anterior = orden.estado
    orden.estado = "ACEPTADA_PROVEEDOR"
    ahora = datetime.now(timezone.utc)
    _registrar_cambio_estado_oc(
        db,
        orden=orden,
        requerimiento=requerimiento,
        usuario_id=usuario_id,
        estado_anterior=anterior,
        estado_nuevo=orden.estado,
        tipo_evento="ORDEN_COMPRA_ACEPTADA_PROVEEDOR",
        accion_auditoria="REGISTRAR_ACEPTACION_INTERNA_ORDEN_COMPRA",
        comentario=_texto(comentario),
    )
    db.flush()
    return OrdenCompraAccionRespuesta(
        orden_compra_id=orden.id,
        codigo=orden.codigo,
        version=orden.version,
        estado_anterior=anterior,
        estado_nuevo=orden.estado,
        comentario=_texto(comentario),
        usuario_id=usuario_id,
        fecha=ahora,
    )

def crear_nueva_version_orden_compra(
    db: Session,
    *,
    orden_compra_id: int,
    datos: OrdenCompraVersionCrear,
    usuario_id: int,
    usuario_rol: str,
) -> OrdenCompraRespuesta:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='ordenes_compra.nueva_version')
    rol = usuario_rol.strip().upper()

    if rol not in ROLES_GESTION:
        raise HTTPException(
            status_code=403,
            detail=(
                "No tiene permiso para crear "
                "una nueva version de la orden."
            ),
        )

    orden_actual = db.scalar(
        select(OrdenCompra)
        .where(
            OrdenCompra.id == orden_compra_id
        )
        .with_for_update()
    )

    if orden_actual is None:
        raise HTTPException(
            status_code=404,
            detail="Orden de compra no encontrada.",
        )

    if not orden_actual.es_actual:
        raise HTTPException(
            status_code=409,
            detail=(
                "Solo la version actual puede "
                "generar una nueva version."
            ),
        )

    if (
        orden_actual.estado
        != "OBSERVADA_PROVEEDOR"
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "Solo una orden "
                "OBSERVADA_PROVEEDOR puede "
                "generar una nueva version."
            ),
        )

    respuesta_proveedor = db.scalar(
        select(
            OrdenCompraRespuestaProveedor
        ).where(
            OrdenCompraRespuestaProveedor
            .orden_compra_id
            == orden_actual.id
        )
    )

    if (
        respuesta_proveedor is None
        or respuesta_proveedor.tipo
        != "OBSERVAR"
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "La orden no tiene una observacion "
                "de proveedor valida para versionar."
            ),
        )

    requerimiento = db.scalar(
        select(Requerimiento)
        .where(
            Requerimiento.id
            == orden_actual.requerimiento_id
        )
        .with_for_update()
    )

    almacen = db.get(
        Almacen,
        orden_actual.almacen_destino_id,
    )

    if (
        requerimiento is None
        or almacen is None
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "La orden tiene referencias "
                "incompletas."
            ),
        )

    _validar_visibilidad(
        requerimiento=requerimiento,
        almacen=almacen,
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
        escritura=True,
    )

    cotizacion = db.scalar(
        select(Cotizacion)
        .where(
            Cotizacion.id
            == orden_actual.cotizacion_id
        )
        .with_for_update()
    )

    if cotizacion is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "La cotizacion asociada "
                "ya no existe."
            ),
        )

    if cotizacion.estado != "APROBADA_PAGO":
        raise HTTPException(
            status_code=409,
            detail=(
                "La cotizacion debe continuar "
                "APROBADA_PAGO."
            ),
        )

    if (
        requerimiento.estado_actual
        != "APROBADO_PAGO"
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "El requerimiento debe continuar "
                "APROBADO_PAGO."
            ),
        )

    ids = [
        item.cotizacion_detalle_id
        for item in datos.detalles
    ]

    if len(ids) != len(set(ids)):
        raise HTTPException(
            status_code=422,
            detail=(
                "No puede repetir un item "
                "de la cotizacion."
            ),
        )

    filas = db.execute(
        select(
            CotizacionDetalle,
            RequerimientoDetalle,
            Producto,
        )
        .select_from(CotizacionDetalle)
        .join(
            RequerimientoDetalle,
            RequerimientoDetalle.id
            == CotizacionDetalle
            .requerimiento_detalle_id,
        )
        .join(
            Producto,
            Producto.id
            == RequerimientoDetalle.producto_id,
        )
        .where(
            CotizacionDetalle.cotizacion_id
            == cotizacion.id,
            CotizacionDetalle.id.in_(ids),
        )
        .with_for_update()
    ).all()

    por_id = {
        cot_det.id: (
            cot_det,
            req_det,
            producto,
        )
        for (
            cot_det,
            req_det,
            producto,
        ) in filas
    }

    if any(
        item_id not in por_id
        for item_id in ids
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                "Uno o mas items no pertenecen "
                "a la cotizacion."
            ),
        )

    anteriores = {
        item.cotizacion_detalle_id: item
        for item in db.scalars(
            select(OrdenCompraDetalle)
            .where(
                OrdenCompraDetalle
                .orden_compra_id
                == orden_actual.id
            )
        ).all()
    }

    preparados = []
    subtotal = Decimal("0.00")

    for numero, entrada in enumerate(
        datos.detalles,
        start=1,
    ):
        (
            cot_det,
            req_det,
            producto,
        ) = por_id[
            entrada.cotizacion_detalle_id
        ]

        cantidad = validar_cantidad_por_unidad(
            entrada.cantidad,
            req_det.unidad_snapshot,
            codigo=producto.codigo,
        )

        if cantidad > cot_det.cantidad:
            raise HTTPException(
                status_code=422,
                detail=(
                    "La cantidad de la nueva "
                    "version no puede superar "
                    "la cantidad cotizada."
                ),
            )

        anterior = anteriores.get(
            cot_det.id
        )

        if (
            entrada.precio_unitario
            is not None
        ):
            precio = Decimal(
                entrada.precio_unitario
            )
        elif anterior is not None:
            precio = Decimal(
                anterior.precio_unitario
            )
        else:
            precio = Decimal(
                cot_det.precio_unitario
            )

        importe = _centimos(
            cantidad * precio
        )

        descripcion = (
            _texto(entrada.descripcion)
            or (
                anterior.descripcion_snapshot
                if anterior is not None
                else req_det.descripcion_snapshot
            )
        )

        preparados.append(
            (
                numero,
                cot_det,
                req_det,
                descripcion,
                cantidad,
                precio,
                importe,
            )
        )

        subtotal += importe

    subtotal = _centimos(
        subtotal
    )

    if subtotal <= Decimal("0.00"):
        raise HTTPException(
            status_code=422,
            detail=(
                "El subtotal de la nueva version "
                "debe ser mayor a cero."
            ),
        )

    igv_porcentaje = Decimal(
        datos.igv_porcentaje
    )

    igv_monto = _centimos(
        subtotal
        * igv_porcentaje
        / Decimal("100")
    )

    total = _centimos(
        subtotal + igv_monto
    )

    version_nueva = (
        orden_actual.version + 1
    )

    existente_version = db.scalar(
        select(OrdenCompra.id)
        .where(
            OrdenCompra.cotizacion_id
            == orden_actual.cotizacion_id,
            OrdenCompra.version
            == version_nueva,
        )
        .limit(1)
    )

    if existente_version is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "La siguiente version de la orden "
                "ya existe."
            ),
        )

    origen_id = (
        orden_actual.orden_origen_id
        or orden_actual.id
    )

    orden_actual.es_actual = False

    # Importante con el indice parcial: primero
    # libera la version actual y luego inserta la nueva.
    db.flush()

    nueva = OrdenCompra(
        codigo=orden_actual.codigo,
        anio=orden_actual.anio,
        mes=orden_actual.mes,
        correlativo=orden_actual.correlativo,
        version=version_nueva,
        es_actual=True,
        orden_origen_id=origen_id,
        requerimiento_id=(
            orden_actual.requerimiento_id
        ),
        cotizacion_id=(
            orden_actual.cotizacion_id
        ),
        proveedor_id=(
            orden_actual.proveedor_id
        ),
        proyecto_id=(
            orden_actual.proyecto_id
        ),
        almacen_destino_id=(
            orden_actual.almacen_destino_id
        ),
        fecha_emision=datos.fecha_emision,
        moneda=orden_actual.moneda,
        proveedor_razon_social_snapshot=(
            orden_actual
            .proveedor_razon_social_snapshot
        ),
        proveedor_ruc_snapshot=(
            orden_actual.proveedor_ruc_snapshot
        ),
        cotizacion_numero_snapshot=(
            orden_actual
            .cotizacion_numero_snapshot
        ),
        proyecto_nombre_snapshot=(
            orden_actual
            .proyecto_nombre_snapshot
        ),
        empresa_compradora_id=orden_actual.empresa_compradora_id,
        **{name: getattr(orden_actual, name) for name in SNAPSHOTS},
        datos_pdf=datos.datos_pdf.model_dump(
            mode="json"
        ),
        subtotal=subtotal,
        igv_porcentaje=igv_porcentaje,
        igv_monto=igv_monto,
        total=total,
        condiciones_generales=_texto(
            datos.condiciones_generales
        ),
        condiciones_pago=_texto(
            datos.condiciones_pago
        ),
        plazo_entrega=_texto(
            datos.plazo_entrega
        ),
        garantia=_texto(
            datos.garantia
        ),
        lugar_entrega=_texto(
            datos.lugar_entrega
        ),
        observacion=_texto(
            datos.observacion
        ),
        estado="BORRADOR",
        creado_por_id=usuario_id,
    )

    db.add(nueva)
    db.flush()

    for (
        numero,
        cot_det,
        req_det,
        descripcion,
        cantidad,
        precio,
        importe,
    ) in preparados:
        db.add(
            OrdenCompraDetalle(
                orden_compra_id=nueva.id,
                cotizacion_detalle_id=(
                    cot_det.id
                ),
                producto_id=(
                    req_det.producto_id
                ),
                item_numero=numero,
                descripcion_snapshot=descripcion,
                unidad_snapshot=(
                    req_det.unidad_snapshot
                ),
                cantidad_cotizada_snapshot=(
                    cot_det.cantidad
                ),
                cantidad=cantidad,
                precio_unitario=precio,
                subtotal=importe,
            )
        )

    db.flush()

    comentario = (
        _texto(
            datos.comentario_version
        )
        or (
            f"Nueva version v{version_nueva} "
            f"creada desde v"
            f"{orden_actual.version} luego de "
            "observacion del proveedor."
        )
    )

    _crear_evento(
        db,
        requerimiento_id=(
            requerimiento.id
        ),
        tipo_evento=(
            "ORDEN_COMPRA_VERSION_CREADA"
        ),
        usuario_id=usuario_id,
        estado_anterior=(
            requerimiento.estado_actual
        ),
        estado_nuevo=(
            requerimiento.estado_actual
        ),
        comentario=comentario,
        entidad_tipo="ORDEN_COMPRA",
        entidad_id=nueva.id,
    )

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion=(
            "CREAR_VERSION_ORDEN_COMPRA"
        ),
        entidad="ORDEN_COMPRA",
        entidad_id=nueva.id,
        detalle=(
            f"{nueva.codigo}: "
            f"v{orden_actual.version} "
            f"-> v{nueva.version}; "
            f"origen {origen_id}; "
            f"total {nueva.moneda} "
            f"{nueva.total}."
        ),
    )

    db.flush()

    return _respuesta(
        db,
        nueva,
    )


def listar_empresas_compradoras(db, *, cotizacion_id, usuario_id, usuario_rol):
    from app.models.empresa_gestionada import EmpresaGestionada
    from app.services.empresa_compradora import datos_fiscales
    actor=contexto_operativo_verificado(db,usuario_id,usuario_rol,permiso_codigo='cotizaciones.orden_compra.crear')
    _contexto(db,cotizacion_id=cotizacion_id,usuario_id=usuario_id,usuario_rol=usuario_rol,escritura=True,bloquear=False)
    empresas=db.scalars(select(EmpresaGestionada).where(EmpresaGestionada.tenant_id==actor.tenant_id,EmpresaGestionada.activo.is_(True)).order_by(EmpresaGestionada.nombre,EmpresaGestionada.id)).all()
    return [dict(id=e.id,nombre=e.razon_social or e.nombre,ruc=e.ruc,completa=datos_fiscales(e) is not None) for e in empresas]
