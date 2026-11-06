from app.services.proyecto_scope import contexto_operativo_verificado, contexto_sesion_verificado
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.movimiento_financiero import (
    MovimientoFinanciero,
    MovimientoFinancieroDetalle,
)
from app.models.orden_compra import (
    OrdenCompra,
    OrdenCompraDetalle,
)
from app.models.proveedor import Proveedor
from app.schemas.movimiento_financiero import (
    PagoOrdenCompraDetalleCrear,
    PagoOrdenCompraDetalleRespuesta,
    PagoOrdenCompraRespuesta,
    PagosOrdenCompraResumenRespuesta,
    PagoOrdenCompraResumenItem,
)
from app.services.auditoria import registrar_auditoria
from app.services.cantidades import validar_cantidad_por_unidad
from app.services.almacen_operativo import codigos_habilitados
from app.services.recepcion_pago import resumen_pago
from app.services.movimiento_financiero import (
    _cot_contexto,
    _crear_evento,
    guardar_evidencia_financiera,
    obtener_movimiento_financiero,
)


CENTIMO = Decimal("0.01")
CERO = Decimal("0.00")


def _centimos(
    valor: Decimal,
) -> Decimal:
    return Decimal(valor).quantize(
        CENTIMO,
        rounding=ROUND_HALF_UP,
    )


def _texto(
    valor: str | None,
) -> str | None:
    if valor is None:
        return None

    limpio = " ".join(
        valor.strip().split()
    )

    return limpio or None


def _estado_pago(
    total: Decimal,
    pagado: Decimal,
) -> str:
    total = _centimos(total)
    pagado = _centimos(pagado)

    if pagado <= CERO:
        return "SIN_PAGO"

    if pagado >= total:
        return "PAGADA"

    return "PAGO_PARCIAL"


def _cargar_contexto_oc(
    db: Session,
    *,
    orden_compra_id: int,
    usuario_id: int,
    usuario_rol: str,
    bloquear: bool,
    exigir_pagable: bool,
):
    orden_ref = db.get(
        OrdenCompra,
        orden_compra_id,
    )

    if orden_ref is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "Orden de compra no encontrada."
            ),
        )

    (
        cotizacion,
        requerimiento,
        almacen,
    ) = _cot_contexto(
        db,
        orden_ref.cotizacion_id,
        usuario_id,
        usuario_rol,
        bloquear=bloquear,
    )

    stmt = (
        select(OrdenCompra)
        .where(
            OrdenCompra.id
            == orden_compra_id
        )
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

    if (
        orden.cotizacion_id
        != cotizacion.id
        or orden.requerimiento_id
        != requerimiento.id
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "La orden de compra tiene "
                "vinculos inconsistentes."
            ),
        )

    if exigir_pagable:
        if not orden.es_actual:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Solo la version actual de la "
                    "orden puede recibir pagos."
                ),
            )

        if (
            orden.estado
            != "ACEPTADA_PROVEEDOR"
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "La orden debe estar "
                    "ACEPTADA_PROVEEDOR para "
                    "registrar pagos."
                ),
            )

    return (
        orden,
        cotizacion,
        requerimiento,
        almacen,
    )


def _importe_pagado_oc(
    db: Session,
    orden_compra_id: int,
) -> Decimal:
    total = db.scalar(
        select(
            func.coalesce(
                func.sum(
                    MovimientoFinanciero.monto
                ),
                0,
            )
        )
        .where(
            MovimientoFinanciero
            .orden_compra_id
            == orden_compra_id,
            MovimientoFinanciero.estado
            == "ACTIVO",
            MovimientoFinanciero.tipo
            == "SALIDA",
            MovimientoFinanciero.categoria
            == "PAGO_PROVEEDOR",
        )
    )

    return _centimos(
        Decimal(total or 0)
    )


def _cantidades_pagadas_oc(
    db: Session,
    orden_compra_id: int,
) -> dict[int, Decimal]:
    filas = db.execute(
        select(
            MovimientoFinancieroDetalle
            .cotizacion_detalle_id,
            func.sum(
                MovimientoFinancieroDetalle
                .cantidad
            ),
        )
        .join(
            MovimientoFinanciero,
            MovimientoFinanciero.id
            == MovimientoFinancieroDetalle
            .movimiento_financiero_id,
        )
        .where(
            MovimientoFinanciero
            .orden_compra_id
            == orden_compra_id,
            MovimientoFinanciero.estado
            == "ACTIVO",
            MovimientoFinanciero.tipo
            == "SALIDA",
            MovimientoFinanciero.categoria
            == "PAGO_PROVEEDOR",
        )
        .group_by(
            MovimientoFinancieroDetalle
            .cotizacion_detalle_id
        )
    ).all()

    return {
        cotizacion_detalle_id: Decimal(
            cantidad or 0
        )
        for (
            cotizacion_detalle_id,
            cantidad,
        ) in filas
    }


async def registrar_pago_orden_compra(
    db: Session,
    *,
    orden_compra_id: int,
    fecha: date,
    medio_pago: str,
    numero_operacion: str,
    numero_documento: str | None,
    observacion: str | None,
    detalles: list[
        PagoOrdenCompraDetalleCrear
    ],
    archivo: UploadFile,
    usuario_id: int,
    usuario_rol: str,
) -> tuple[
    PagoOrdenCompraRespuesta,
    Path,
]:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='ordenes_compra.pagos.crear')
    (
        orden,
        cotizacion,
        requerimiento,
        _almacen,
    ) = _cargar_contexto_oc(
        db,
        orden_compra_id=orden_compra_id,
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
        bloquear=True,
        exigir_pagable=True,
    )

    if not detalles:
        raise HTTPException(
            status_code=422,
            detail=(
                "Debe seleccionar al menos "
                "un item para registrar el pago."
            ),
        )

    operacion = _texto(
        numero_operacion
    )

    if not operacion:
        raise HTTPException(
            status_code=422,
            detail=(
                "El numero de operacion "
                "es obligatorio."
            ),
        )

    medio = _texto(
        medio_pago
    )

    if not medio:
        raise HTTPException(
            status_code=422,
            detail=(
                "El medio de pago "
                "es obligatorio."
            ),
        )

    legado = db.scalar(
        select(
            MovimientoFinanciero.id
        )
        .where(
            MovimientoFinanciero
            .cotizacion_id
            == cotizacion.id,
            MovimientoFinanciero
            .orden_compra_id
            .is_(None),
            MovimientoFinanciero.estado
            == "ACTIVO",
            MovimientoFinanciero.tipo
            == "SALIDA",
            MovimientoFinanciero.categoria
            == "PAGO_PROVEEDOR",
        )
        .limit(1)
    )

    if legado is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "La cotizacion tiene un pago "
                "legacy sin orden de compra "
                "asociada. No se pueden mezclar "
                "ambos flujos."
            ),
        )

    duplicado = db.scalar(
        select(
            MovimientoFinanciero.id
        )
        .where(
            MovimientoFinanciero
            .orden_compra_id
            == orden.id,
            MovimientoFinanciero.estado
            == "ACTIVO",
            func.upper(
                MovimientoFinanciero
                .numero_operacion
            )
            == operacion.upper(),
        )
        .limit(1)
    )

    if duplicado is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe un pago activo "
                "con ese numero de operacion "
                "para la orden."
            ),
        )

    proveedor = db.get(
        Proveedor,
        orden.proveedor_id,
    )

    if proveedor is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "No se encontro el proveedor "
                "de la orden de compra."
            ),
        )

    orden_detalles = db.scalars(
        select(
            OrdenCompraDetalle
        )
        .where(
            OrdenCompraDetalle
            .orden_compra_id
            == orden.id
        )
        .order_by(
            OrdenCompraDetalle.item_numero
        )
        .with_for_update()
    ).all()

    if not orden_detalles:
        raise HTTPException(
            status_code=409,
            detail=(
                "La orden no tiene detalles."
            ),
        )

    por_cotizacion_detalle = {
        item.cotizacion_detalle_id: item
        for item in orden_detalles
    }

    ids = [
        item.cotizacion_detalle_id
        for item in detalles
    ]

    if len(ids) != len(set(ids)):
        raise HTTPException(
            status_code=422,
            detail=(
                "No puede repetir un item "
                "dentro del mismo pago."
            ),
        )

    faltantes = [
        detalle_id
        for detalle_id in ids
        if detalle_id
        not in por_cotizacion_detalle
    ]

    if faltantes:
        raise HTTPException(
            status_code=422,
            detail=(
                "Uno o mas items no pertenecen "
                "a esta orden de compra."
            ),
        )

    pagado_antes = _importe_pagado_oc(
        db,
        orden.id,
    )

    total_oc = _centimos(
        Decimal(orden.total)
    )

    saldo_antes = _centimos(
        total_oc - pagado_antes
    )

    if saldo_antes <= CERO:
        raise HTTPException(
            status_code=409,
            detail=(
                "La orden de compra ya se "
                "encuentra totalmente pagada."
            ),
        )

    cantidades_anteriores = (
        _cantidades_pagadas_oc(
            db,
            orden.id,
        )
    )

    preparados = []
    cantidades_este_pago = {}
    base_pago = CERO

    for entrada in detalles:
        orden_detalle = (
            por_cotizacion_detalle[
                entrada.cotizacion_detalle_id
            ]
        )

        cantidad = (
            validar_cantidad_por_unidad(
                entrada.cantidad,
                orden_detalle
                .unidad_snapshot,
                codigo=None,
            )
        )

        anterior = Decimal(
            cantidades_anteriores.get(
                orden_detalle
                .cotizacion_detalle_id,
                0,
            )
        )

        cantidad_orden = Decimal(
            orden_detalle.cantidad
        )

        pendiente = (
            cantidad_orden
            - anterior
        )

        if pendiente <= 0:
            raise HTTPException(
                status_code=409,
                detail=(
                    "El item "
                    f"{orden_detalle.item_numero} "
                    "ya fue pagado completamente."
                ),
            )

        if cantidad > pendiente:
            raise HTTPException(
                status_code=422,
                detail=(
                    "La cantidad del item "
                    f"{orden_detalle.item_numero} "
                    "supera la cantidad pendiente "
                    f"de pago ({pendiente})."
                ),
            )

        precio = Decimal(
            orden_detalle.precio_unitario
        )

        subtotal = _centimos(
            cantidad * precio
        )

        base_pago += subtotal

        cantidades_este_pago[
            orden_detalle
            .cotizacion_detalle_id
        ] = cantidad

        preparados.append(
            (
                orden_detalle,
                cantidad,
                precio,
                subtotal,
                anterior,
            )
        )

    base_pago = _centimos(
        base_pago
    )

    if base_pago <= CERO:
        raise HTTPException(
            status_code=422,
            detail=(
                "El importe base del pago "
                "debe ser mayor a cero."
            ),
        )

    items_completos = all(
        (
            Decimal(
                cantidades_anteriores.get(
                    item.cotizacion_detalle_id,
                    0,
                )
            )
            + Decimal(
                cantidades_este_pago.get(
                    item.cotizacion_detalle_id,
                    0,
                )
            )
        )
        >= Decimal(item.cantidad)
        for item in orden_detalles
    )

    igv_pago = _centimos(
        base_pago
        * Decimal(
            orden.igv_porcentaje
        )
        / Decimal("100")
    )

    importe_calculado = _centimos(
        base_pago
        + igv_pago
    )

    if items_completos:
        importe_pago = saldo_antes
    else:
        importe_pago = (
            importe_calculado
        )

        if (
            importe_pago
            >= saldo_antes
        ):
            raise HTTPException(
                status_code=422,
                detail=(
                    "El pago agotaria el saldo "
                    "de la orden sin completar "
                    "todas sus cantidades."
                ),
            )

    if importe_pago <= CERO:
        raise HTTPException(
            status_code=422,
            detail=(
                "El importe del pago debe "
                "ser mayor a cero."
            ),
        )

    movimiento = MovimientoFinanciero(
        tipo="SALIDA",
        fecha=fecha,
        categoria="PAGO_PROVEEDOR",
        descripcion=(
            f"Pago de orden de compra "
            f"{orden.codigo} "
            f"v{orden.version}."
        ),
        tipo_tercero="PROVEEDOR",
        tercero_nombre=(
            proveedor.razon_social
        ),
        proveedor_id=proveedor.id,
        medio_pago=medio,
        numero_documento=_texto(
            numero_documento
        ),
        numero_operacion=operacion,
        moneda=orden.moneda,
        monto=importe_pago,
        observacion=_texto(
            observacion
        ),
        cotizacion_id=(
            orden.cotizacion_id
        ),
        orden_compra_id=(
            orden.id
        ),
        compra_movimiento_id=None,
        estado="ACTIVO",
        usuario_registro_id=(
            usuario_id
        ),
    )

    db.add(movimiento)
    db.flush()

    detalles_respuesta = []

    for (
        orden_detalle,
        cantidad,
        precio,
        subtotal,
        anterior,
    ) in preparados:
        registro = (
            MovimientoFinancieroDetalle(
                movimiento_financiero_id=(
                    movimiento.id
                ),
                cotizacion_detalle_id=(
                    orden_detalle
                    .cotizacion_detalle_id
                ),
                producto_id=(
                    orden_detalle
                    .producto_id
                ),
                cantidad=cantidad,
                precio_unitario=precio,
                subtotal=subtotal,
            )
        )

        db.add(registro)
        db.flush()

        acumulada = (
            anterior
            + cantidad
        )

        pendiente = (
            Decimal(
                orden_detalle.cantidad
            )
            - acumulada
        )

        if pendiente < 0:
            pendiente = Decimal("0")

        detalles_respuesta.append(
            PagoOrdenCompraDetalleRespuesta(
                cotizacion_detalle_id=(
                    orden_detalle
                    .cotizacion_detalle_id
                ),
                producto_id=(
                    orden_detalle
                    .producto_id
                ),
                cantidad_orden=(
                    orden_detalle.cantidad
                ),
                cantidad_pagada_este_pago=(
                    cantidad
                ),
                cantidad_pagada_acumulada=(
                    acumulada
                ),
                cantidad_pendiente=(
                    pendiente
                ),
                precio_unitario=precio,
                subtotal_base_pago=(
                    subtotal
                ),
            )
        )

    evidencia, ruta = (
        await guardar_evidencia_financiera(
            db,
            movimiento_id=(
                movimiento.id
            ),
            archivo=archivo,
            observacion=(
                "Evidencia bancaria del "
                f"pago de {orden.codigo} "
                f"v{orden.version}."
            ),
            usuario_id=usuario_id,
            usuario_rol=usuario_rol,
        )
    )

    if evidencia.id is None:
        raise HTTPException(
            status_code=500,
            detail=(
                "No se pudo registrar "
                "la evidencia del pago."
            ),
        )

    acumulado = _centimos(
        pagado_antes
        + importe_pago
    )

    if items_completos:
        acumulado = total_oc

    saldo = _centimos(
        total_oc
        - acumulado
    )

    if saldo < CERO:
        saldo = CERO

    estado_pago = _estado_pago(
        total_oc,
        acumulado,
    )

    estado_req_anterior = (
        requerimiento.estado_actual
    )

    if estado_pago == "PAGADA":
        cotizacion.estado = "PAGADA"
        requerimiento.estado_actual = (
            "PAGADO"
        )

    db.flush()

    _crear_evento(
        db,
        requerimiento_id=(
            requerimiento.id
        ),
        tipo_evento=(
            "PAGO_ORDEN_COMPRA_REGISTRADO"
        ),
        usuario_id=usuario_id,
        estado_anterior=(
            estado_req_anterior
        ),
        estado_nuevo=(
            requerimiento.estado_actual
        ),
        comentario=(
            f"Pago OC {orden.codigo} "
            f"v{orden.version}: "
            f"{orden.moneda} "
            f"{importe_pago}. "
            f"Acumulado {acumulado}; "
            f"saldo {saldo}; "
            f"estado {estado_pago}. "
            f"Operacion {operacion}."
        ),
        entidad_tipo=(
            "MOVIMIENTO_FINANCIERO"
        ),
        entidad_id=(
            movimiento.id
        ),
    )

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion=(
            "REGISTRAR_PAGO_ORDEN_COMPRA"
        ),
        entidad=(
            "MOVIMIENTO_FINANCIERO"
        ),
        entidad_id=movimiento.id,
        detalle=(
            f"{orden.codigo} "
            f"v{orden.version}: "
            f"pago {orden.moneda} "
            f"{importe_pago}; "
            f"acumulado {acumulado}; "
            f"saldo {saldo}; "
            f"{len(detalles_respuesta)} "
            "item(s)."
        ),
    )

    db.flush()

    return (
        PagoOrdenCompraRespuesta(
            movimiento=(
                obtener_movimiento_financiero(
                    db,
                    movimiento_id=(
                        movimiento.id
                    ),
                    usuario_rol=(
                        usuario_rol
                    ),
                )
            ),
            orden_compra_id=(
                orden.id
            ),
            orden_compra_codigo=(
                orden.codigo
            ),
            orden_compra_version=(
                orden.version
            ),
            moneda=orden.moneda,
            total_oc=total_oc,
            importe_pago=(
                importe_pago
            ),
            importe_pagado_acumulado=(
                acumulado
            ),
            saldo_pendiente=(
                saldo
            ),
            estado_pago=(
                estado_pago
            ),
            detalles_pagados=(
                detalles_respuesta
            ),
        ),
        ruta,
    )


def listar_pagos_orden_compra(
    db: Session,
    *,
    orden_compra_id: int,
    usuario_id: int,
    usuario_rol: str,
) -> PagosOrdenCompraResumenRespuesta:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='ordenes_compra.pagos.ver')
    (
        orden,
        _cotizacion,
        _requerimiento,
        _almacen,
    ) = _cargar_contexto_oc(
        db,
        orden_compra_id=(
            orden_compra_id
        ),
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
        bloquear=False,
        exigir_pagable=False,
    )

    try:
        contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='compras.crear')
        recepcion_permitida = orden.es_actual and orden.estado == 'ACEPTADA_PROVEEDOR' and _almacen.codigo in codigos_habilitados(db, usuario_rol)
    except HTTPException as error:
        if error.status_code != 403:
            raise
        recepcion_permitida = False
    movimientos = db.scalars(
        select(
            MovimientoFinanciero
        )
        .where(
            MovimientoFinanciero
            .orden_compra_id
            == orden.id,
            MovimientoFinanciero.estado
            == "ACTIVO",
            MovimientoFinanciero.tipo
            == "SALIDA",
            MovimientoFinanciero.categoria
            == "PAGO_PROVEEDOR",
        )
        .order_by(
            MovimientoFinanciero.fecha,
            MovimientoFinanciero.id,
        )
    ).all()

    detalles_recepcion = {}
    for detalle in db.scalars(select(MovimientoFinancieroDetalle).where(MovimientoFinancieroDetalle.movimiento_financiero_id.in_([item.id for item in movimientos]))).all():
        detalles_recepcion.setdefault(detalle.movimiento_financiero_id, []).append(detalle)
    pagado = _importe_pagado_oc(
        db,
        orden.id,
    )

    total = _centimos(
        Decimal(
            orden.total
        )
    )

    saldo = _centimos(
        total
        - pagado
    )

    if saldo < CERO:
        saldo = CERO

    return (
        PagosOrdenCompraResumenRespuesta(
            orden_compra_id=(
                orden.id
            ),
            orden_compra_codigo=(
                orden.codigo
            ),
            orden_compra_version=(
                orden.version
            ),
            moneda=orden.moneda,
            total_oc=total,
            importe_pagado=pagado,
            saldo_pendiente=saldo,
            estado_pago=(
                _estado_pago(
                    total,
                    pagado,
                )
            ),
            recepcion_permitida=recepcion_permitida,
            cantidad_pagos=(
                len(movimientos)
            ),
            pagos=[
                PagoOrdenCompraResumenItem(**obtener_movimiento_financiero(
                    db,
                    movimiento_id=(
                        item.id
                    ),
                    usuario_rol=(
                        usuario_rol
                    ),
                ).model_dump(), **resumen_pago(db, item, detalles_recepcion.get(item.id, [])))
                for item in movimientos
            ],
        )
    )
