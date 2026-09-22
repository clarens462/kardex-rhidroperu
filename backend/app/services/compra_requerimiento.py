from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.inventario_fisico import (
    OperacionPendienteInventario,
)
from app.models.movimiento import (
    Movimiento,
    MovimientoDetalle,
)
from app.models.movimiento_financiero import (
    MovimientoFinanciero,
    MovimientoFinancieroDetalle,
)
from app.models.requerimiento import (
    Cotizacion,
    Requerimiento,
)
from app.schemas.compra import (
    CompraCrear,
    CompraDesdePagoCrear,
    CompraDetalleCrear,
    CompraRespuesta,
)
from app.schemas.inventario_fisico import (
    OperacionPendienteInventarioRespuesta,
)
from app.services.auditoria import registrar_auditoria
from app.services.cola_inventario import (
    intentar_encolar_compra,
)
from app.services.compra import registrar_compra
from app.services.cotizacion import _crear_evento


META_INTEGRACION = "_integracion_requerimiento"


def _texto_opcional(valor: str | None) -> str | None:
    if valor is None:
        return None

    limpio = valor.strip()
    return limpio or None


def _cargar_contexto_pagado(
    db: Session,
    cotizacion_id: int,
) -> tuple[
    Cotizacion,
    Requerimiento,
    MovimientoFinanciero,
    Almacen,
    list[MovimientoFinancieroDetalle],
]:
    cotizacion = db.scalar(
        select(Cotizacion)
        .where(Cotizacion.id == cotizacion_id)
        .with_for_update()
    )

    if cotizacion is None:
        raise HTTPException(
            status_code=404,
            detail="Cotizacion no encontrada.",
        )

    requerimiento = db.scalar(
        select(Requerimiento)
        .where(
            Requerimiento.id
            == cotizacion.requerimiento_id
        )
        .with_for_update()
    )

    if requerimiento is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El requerimiento de la cotizacion "
                "ya no existe."
            ),
        )

    if cotizacion.estado != "PAGADA":
        raise HTTPException(
            status_code=409,
            detail=(
                "La cotizacion debe estar PAGADA "
                "antes de registrar la compra."
            ),
        )

    movimiento_financiero = db.scalar(
        select(MovimientoFinanciero)
        .where(
            MovimientoFinanciero.cotizacion_id
            == cotizacion.id
        )
        .with_for_update()
    )

    if movimiento_financiero is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "La cotizacion pagada no tiene "
                "movimiento financiero asociado."
            ),
        )

    if (
        movimiento_financiero.tipo != "SALIDA"
        or movimiento_financiero.estado != "ACTIVO"
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "El movimiento financiero asociado "
                "no esta activo como salida."
            ),
        )

    if (
        movimiento_financiero.compra_movimiento_id
        is not None
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "El pago ya esta vinculado a una compra."
            ),
        )

    if requerimiento.estado_actual != "PAGADO":
        raise HTTPException(
            status_code=409,
            detail=(
                "El requerimiento debe estar PAGADO "
                "antes de registrar la compra."
            ),
        )

    almacen = db.scalar(
        select(Almacen)
        .where(
            Almacen.id == requerimiento.almacen_destino_id
        )
        .with_for_update()
    )

    if almacen is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El almacen destino del requerimiento "
                "ya no existe."
            ),
        )

    if not almacen.activo:
        raise HTTPException(
            status_code=409,
            detail=(
                "El almacen destino del requerimiento "
                "esta inactivo."
            ),
        )

    detalles_pagados = db.scalars(
        select(MovimientoFinancieroDetalle)
        .where(
            MovimientoFinancieroDetalle
            .movimiento_financiero_id
            == movimiento_financiero.id
        )
        .order_by(
            MovimientoFinancieroDetalle.id
        )
        .with_for_update()
    ).all()

    if not detalles_pagados:
        raise HTTPException(
            status_code=409,
            detail=(
                "El pago no contiene items pagados "
                "para convertir en compra."
            ),
        )

    return (
        cotizacion,
        requerimiento,
        movimiento_financiero,
        almacen,
        detalles_pagados,
    )


def _buscar_compra_pendiente_del_pago(
    db: Session,
    *,
    almacen_id: int,
    movimiento_financiero_id: int,
) -> OperacionPendienteInventario | None:
    operaciones = db.scalars(
        select(OperacionPendienteInventario)
        .where(
            OperacionPendienteInventario.almacen_id
            == almacen_id,
            OperacionPendienteInventario.tipo
            == "COMPRA",
            OperacionPendienteInventario.estado.in_(
                (
                    "PENDIENTE",
                    "APLICANDO",
                    "ERROR",
                )
            ),
        )
        .order_by(
            OperacionPendienteInventario.id
        )
        .with_for_update()
    ).all()

    for operacion in operaciones:
        payload = operacion.payload or {}
        metadata = payload.get(META_INTEGRACION)

        if not isinstance(metadata, dict):
            continue

        try:
            id_pago = int(
                metadata.get(
                    "movimiento_financiero_id"
                )
            )
        except (
            TypeError,
            ValueError,
        ):
            continue

        if id_pago == movimiento_financiero_id:
            return operacion

    return None


def _datos_compra_desde_pago(
    *,
    entrada: CompraDesdePagoCrear,
    cotizacion: Cotizacion,
    requerimiento: Requerimiento,
    movimiento_financiero: MovimientoFinanciero,
    almacen: Almacen,
    detalles_pagados: list[
        MovimientoFinancieroDetalle
    ],
) -> CompraCrear:
    detalles = [
        CompraDetalleCrear(
            producto_id=item.producto_id,
            cantidad=item.cantidad,
            costo_unitario=item.precio_unitario,
        )
        for item in detalles_pagados
    ]

    referencia = (
        f"Compra vinculada al requerimiento "
        f"{requerimiento.codigo}, "
        f"cotizacion {cotizacion.id} y "
        f"pago {movimiento_financiero.id}."
    )

    observacion_usuario = _texto_opcional(
        entrada.observacion
    )

    observacion = (
        f"{observacion_usuario}\n{referencia}"
        if observacion_usuario
        else referencia
    )

    return CompraCrear(
        fecha=entrada.fecha,
        proveedor_id=cotizacion.proveedor_id,
        almacen_codigo=almacen.codigo,
        documento_pendiente=(
            entrada.documento_pendiente
        ),
        tipo_documento=(
            _texto_opcional(
                entrada.tipo_documento
            )
        ),
        numero_documento=(
            _texto_opcional(
                entrada.numero_documento
            )
        ),
        motivo_factura_pendiente=(
            _texto_opcional(
                entrada.motivo_factura_pendiente
            )
        ),
        observacion=observacion,
        detalles=detalles,
    )


def _validar_compra_contra_pago(
    db: Session,
    *,
    compra_movimiento_id: int,
    requerimiento: Requerimiento,
    cotizacion: Cotizacion,
    movimiento_financiero: MovimientoFinanciero,
) -> Movimiento:
    movimiento = db.scalar(
        select(Movimiento)
        .where(
            Movimiento.id
            == compra_movimiento_id
        )
        .with_for_update()
    )

    if movimiento is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "No se encontro el movimiento "
                "de compra generado."
            ),
        )

    if (
        movimiento.tipo != "COMPRA"
        or movimiento.estado != "CONFIRMADO"
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "El movimiento generado no es "
                "una compra confirmada."
            ),
        )

    if (
        movimiento.almacen_id
        != requerimiento.almacen_destino_id
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "La compra no corresponde al almacen "
                "del requerimiento."
            ),
        )

    if (
        movimiento.proveedor_id
        != cotizacion.proveedor_id
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "La compra no corresponde al proveedor "
                "de la cotizacion."
            ),
        )

    pagados = db.scalars(
        select(MovimientoFinancieroDetalle)
        .where(
            MovimientoFinancieroDetalle
            .movimiento_financiero_id
            == movimiento_financiero.id
        )
        .order_by(
            MovimientoFinancieroDetalle.producto_id
        )
        .with_for_update()
    ).all()

    comprados = db.scalars(
        select(MovimientoDetalle)
        .where(
            MovimientoDetalle.movimiento_id
            == movimiento.id
        )
        .order_by(
            MovimientoDetalle.producto_id
        )
        .with_for_update()
    ).all()

    if len(pagados) != len(comprados):
        raise HTTPException(
            status_code=409,
            detail=(
                "Los items de la compra no coinciden "
                "con los items realmente pagados."
            ),
        )

    pagados_por_producto = {
        item.producto_id: item
        for item in pagados
    }

    comprados_por_producto = {
        item.producto_id: item
        for item in comprados
    }

    if (
        len(pagados_por_producto) != len(pagados)
        or len(comprados_por_producto) != len(comprados)
        or set(pagados_por_producto)
        != set(comprados_por_producto)
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "Los productos de la compra no coinciden "
                "con los productos realmente pagados."
            ),
        )

    for producto_id, pagado in (
        pagados_por_producto.items()
    ):
        comprado = comprados_por_producto[
            producto_id
        ]

        if (
            Decimal(comprado.cantidad)
            != Decimal(pagado.cantidad)
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "La cantidad comprada no coincide "
                    "con la cantidad pagada para "
                    f"producto_id {producto_id}."
                ),
            )

        if (
            Decimal(comprado.costo_unitario)
            != Decimal(pagado.precio_unitario)
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "El costo unitario de la compra "
                    "no coincide con el precio pagado "
                    f"para producto_id {producto_id}."
                ),
            )

    return movimiento


def finalizar_vinculo_compra_requerimiento(
    db: Session,
    *,
    requerimiento_id: int,
    cotizacion_id: int,
    movimiento_financiero_id: int,
    compra_movimiento_id: int,
    usuario_id: int,
) -> None:
    requerimiento = db.scalar(
        select(Requerimiento)
        .where(
            Requerimiento.id
            == requerimiento_id
        )
        .with_for_update()
    )

    cotizacion = db.scalar(
        select(Cotizacion)
        .where(
            Cotizacion.id == cotizacion_id
        )
        .with_for_update()
    )

    movimiento_financiero = db.scalar(
        select(MovimientoFinanciero)
        .where(
            MovimientoFinanciero.id
            == movimiento_financiero_id
        )
        .with_for_update()
    )

    if (
        requerimiento is None
        or cotizacion is None
        or movimiento_financiero is None
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "No se pudo recuperar la trazabilidad "
                "requerimiento-cotizacion-pago."
            ),
        )

    if (
        cotizacion.requerimiento_id
        != requerimiento.id
        or movimiento_financiero.cotizacion_id
        != cotizacion.id
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "La trazabilidad del pago no coincide "
                "con el requerimiento."
            ),
        )

    if cotizacion.estado != "PAGADA":
        raise HTTPException(
            status_code=409,
            detail=(
                "La cotizacion vinculada ya no esta PAGADA."
            ),
        )

    if movimiento_financiero.estado != "ACTIVO":
        raise HTTPException(
            status_code=409,
            detail=(
                "El movimiento financiero vinculado "
                "no esta ACTIVO."
            ),
        )

    if (
        movimiento_financiero.compra_movimiento_id
        is not None
    ):
        if (
            movimiento_financiero.compra_movimiento_id
            == compra_movimiento_id
            and requerimiento.estado_actual
            == "COMPRA_REGISTRADA"
        ):
            return

        raise HTTPException(
            status_code=409,
            detail=(
                "El pago ya esta vinculado "
                "a otra compra."
            ),
        )

    if requerimiento.estado_actual != "PAGADO":
        raise HTTPException(
            status_code=409,
            detail=(
                "El requerimiento debe estar PAGADO "
                "para registrar su compra."
            ),
        )

    _validar_compra_contra_pago(
        db,
        compra_movimiento_id=(
            compra_movimiento_id
        ),
        requerimiento=requerimiento,
        cotizacion=cotizacion,
        movimiento_financiero=(
            movimiento_financiero
        ),
    )

    anterior = requerimiento.estado_actual

    movimiento_financiero.compra_movimiento_id = (
        compra_movimiento_id
    )

    requerimiento.estado_actual = (
        "COMPRA_REGISTRADA"
    )

    db.flush()

    _crear_evento(
        db,
        requerimiento_id=requerimiento.id,
        tipo_evento="COMPRA_REGISTRADA",
        usuario_id=usuario_id,
        estado_anterior=anterior,
        estado_nuevo=(
            requerimiento.estado_actual
        ),
        comentario=(
            f"Compra {compra_movimiento_id} "
            f"registrada desde el pago "
            f"{movimiento_financiero.id} "
            f"de la cotizacion {cotizacion.id}."
        ),
        entidad_tipo="MOVIMIENTO",
        entidad_id=compra_movimiento_id,
    )

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion=(
            "VINCULAR_COMPRA_REQUERIMIENTO"
        ),
        entidad="MOVIMIENTO",
        entidad_id=compra_movimiento_id,
        detalle=(
            f"{requerimiento.codigo}: "
            f"compra {compra_movimiento_id} "
            f"vinculada al pago "
            f"{movimiento_financiero.id} "
            f"y cotizacion {cotizacion.id}."
        ),
    )

    db.flush()


def finalizar_compra_requerimiento_desde_cola(
    db: Session,
    *,
    pendiente: OperacionPendienteInventario,
    movimiento_id: int,
    usuario_id: int,
) -> None:
    payload = pendiente.payload or {}

    metadata = payload.get(
        META_INTEGRACION
    )

    if not isinstance(metadata, dict):
        return

    try:
        requerimiento_id = int(
            metadata["requerimiento_id"]
        )
        cotizacion_id = int(
            metadata["cotizacion_id"]
        )
        movimiento_financiero_id = int(
            metadata["movimiento_financiero_id"]
        )
    except (
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        raise HTTPException(
            status_code=409,
            detail=(
                "La compra pendiente tiene metadatos "
                "de requerimiento invalidos."
            ),
        ) from exc

    finalizar_vinculo_compra_requerimiento(
        db,
        requerimiento_id=requerimiento_id,
        cotizacion_id=cotizacion_id,
        movimiento_financiero_id=(
            movimiento_financiero_id
        ),
        compra_movimiento_id=movimiento_id,
        usuario_id=usuario_id,
    )


def registrar_compra_desde_pago(
    db: Session,
    *,
    cotizacion_id: int,
    datos: CompraDesdePagoCrear,
    usuario_id: int,
    usuario_rol: str,
) -> (
    CompraRespuesta
    | OperacionPendienteInventarioRespuesta
):
    (
        cotizacion,
        requerimiento,
        movimiento_financiero,
        almacen,
        detalles_pagados,
    ) = _cargar_contexto_pagado(
        db,
        cotizacion_id,
    )

    pendiente_existente = (
        _buscar_compra_pendiente_del_pago(
            db,
            almacen_id=almacen.id,
            movimiento_financiero_id=(
                movimiento_financiero.id
            ),
        )
    )

    if pendiente_existente is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Este pago ya tiene una compra "
                "pendiente por inventario fisico."
            ),
        )

    compra = _datos_compra_desde_pago(
        entrada=datos,
        cotizacion=cotizacion,
        requerimiento=requerimiento,
        movimiento_financiero=(
            movimiento_financiero
        ),
        almacen=almacen,
        detalles_pagados=detalles_pagados,
    )

    pendiente = intentar_encolar_compra(
        db=db,
        datos=compra,
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
    )

    if pendiente is not None:
        operacion = db.scalar(
            select(
                OperacionPendienteInventario
            )
            .where(
                OperacionPendienteInventario.id
                == pendiente.id
            )
            .with_for_update()
        )

        if operacion is None:
            raise HTTPException(
                status_code=500,
                detail=(
                    "No se pudo recuperar la compra "
                    "pendiente recien creada."
                ),
            )

        payload = dict(
            operacion.payload or {}
        )

        payload[META_INTEGRACION] = {
            "version": 1,
            "requerimiento_id": (
                requerimiento.id
            ),
            "cotizacion_id": (
                cotizacion.id
            ),
            "movimiento_financiero_id": (
                movimiento_financiero.id
            ),
        }

        operacion.payload = payload

        _crear_evento(
            db,
            requerimiento_id=(
                requerimiento.id
            ),
            tipo_evento=(
                "COMPRA_ENCOLADA_INVENTARIO"
            ),
            usuario_id=usuario_id,
            estado_anterior=(
                requerimiento.estado_actual
            ),
            estado_nuevo=(
                requerimiento.estado_actual
            ),
            comentario=(
                f"Compra del pago "
                f"{movimiento_financiero.id} "
                f"encolada por inventario fisico "
                f"{pendiente.inventario_codigo}. "
                "El stock aun no fue modificado."
            ),
            entidad_tipo=(
                "OPERACION_PENDIENTE_INVENTARIO"
            ),
            entidad_id=operacion.id,
        )

        registrar_auditoria(
            db=db,
            usuario_id=usuario_id,
            accion=(
                "ENCOLAR_COMPRA_REQUERIMIENTO"
            ),
            entidad=(
                "OPERACION_PENDIENTE_INVENTARIO"
            ),
            entidad_id=operacion.id,
            detalle=(
                f"{requerimiento.codigo}: "
                f"compra del pago "
                f"{movimiento_financiero.id} "
                "encolada por inventario fisico."
            ),
        )

        db.flush()

        return pendiente

    respuesta = registrar_compra(
        db=db,
        datos=compra,
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
    )

    finalizar_vinculo_compra_requerimiento(
        db,
        requerimiento_id=requerimiento.id,
        cotizacion_id=cotizacion.id,
        movimiento_financiero_id=(
            movimiento_financiero.id
        ),
        compra_movimiento_id=(
            respuesta.movimiento_id
        ),
        usuario_id=usuario_id,
    )

    return respuesta
