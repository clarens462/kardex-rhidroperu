from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.consumo_fifo import ConsumoFIFO
from app.models.lote import Lote
from app.models.movimiento import (
    Movimiento,
    MovimientoDetalle,
)
from app.models.producto import Producto
from app.models.proyecto import Proyecto
from app.models.stock import StockAlmacen
from app.schemas.entrega import (
    EntregaCrear,
    EntregaDetalleRespuesta,
    EntregaFIFORespuesta,
    EntregaRespuesta,
)
from app.services.auditoria import registrar_auditoria


MONEDA_4 = Decimal("0.0001")
COSTO_6 = Decimal("0.000001")


def registrar_entrega(
    db: Session,
    datos: EntregaCrear,
    usuario_id: int,
) -> EntregaRespuesta:
    """
    Construye una entrega completa usando FIFO.

    IMPORTANTE:
    - Bloquea las filas involucradas.
    - Consume primero los lotes más antiguos.
    - Actualiza lotes y stock.
    - Crea consumos_fifo.
    - Registra auditoría.
    - NO hace commit.
    - El caller decide commit o rollback.
    """

    # =====================================================
    # 1. ALMACEN
    # =====================================================

    almacen = db.scalar(
        select(Almacen)
        .where(
            Almacen.codigo == "ALM-001"
        )
    )

    if almacen is None:
        raise HTTPException(
            status_code=500,
            detail="No existe el almacen ALM-001.",
        )

    if not almacen.activo:
        raise HTTPException(
            status_code=400,
            detail="El almacen ALM-001 esta inactivo.",
        )

    # =====================================================
    # 2. PROYECTO
    # =====================================================

    proyecto = db.scalar(
        select(Proyecto)
        .where(
            Proyecto.id == datos.proyecto_id
        )
        .with_for_update()
    )

    if proyecto is None:
        raise HTTPException(
            status_code=404,
            detail="Proyecto no encontrado.",
        )

    if proyecto.estado.upper() != "ACTIVO":
        raise HTTPException(
            status_code=400,
            detail="El proyecto esta inactivo.",
        )

    # =====================================================
    # 3. EVITAR PRODUCTOS REPETIDOS
    # =====================================================

    ids_productos = [
        detalle.producto_id
        for detalle in datos.detalles
    ]

    if len(ids_productos) != len(set(ids_productos)):
        raise HTTPException(
            status_code=400,
            detail=(
                "No se puede repetir el mismo producto "
                "dentro de una entrega."
            ),
        )

    # =====================================================
    # 4. EVITAR DOCUMENTO DUPLICADO
    # =====================================================

    tipo_documento = datos.tipo_documento.strip()
    numero_documento = datos.numero_documento.strip()

    documento_existente = db.scalar(
        select(Movimiento.id)
        .where(
            Movimiento.tipo == "ENTREGA",
            Movimiento.proyecto_id == proyecto.id,
            Movimiento.tipo_documento == tipo_documento,
            Movimiento.numero_documento == numero_documento,
            Movimiento.estado == "CONFIRMADO",
        )
        .limit(1)
    )

    if documento_existente is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe una entrega confirmada "
                "con ese documento para el proyecto."
            ),
        )

    # =====================================================
    # 5. VALIDAR Y BLOQUEAR PRODUCTOS
    # =====================================================

    productos = {}

    for producto_id in sorted(ids_productos):
        producto = db.scalar(
            select(Producto)
            .where(
                Producto.id == producto_id
            )
            .with_for_update()
        )

        if producto is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"Producto {producto_id} "
                    "no encontrado."
                ),
            )

        if not producto.activo:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"El producto {producto.codigo} "
                    "esta inactivo."
                ),
            )

        productos[producto_id] = producto

    # =====================================================
    # 6. CREAR CABECERA
    # =====================================================

    movimiento = Movimiento(
        tipo="ENTREGA",
        fecha=datos.fecha,
        almacen_id=almacen.id,
        proyecto_id=proyecto.id,
        proveedor_id=None,
        usuario_id=usuario_id,
        tipo_documento=tipo_documento,
        numero_documento=numero_documento,
        observacion=(
            datos.observacion.strip()
            if datos.observacion
            and datos.observacion.strip()
            else "Salida valorizada mediante FIFO"
        ),
        estado="CONFIRMADO",
        origen="SISTEMA",
        usuario_legacy=None,
        fecha_registro_legacy=None,
    )

    db.add(movimiento)
    db.flush()

    # =====================================================
    # 7. PROCESAR PRODUCTOS EN ORDEN ESTABLE
    # =====================================================

    entradas_por_producto = {
        detalle.producto_id: detalle
        for detalle in datos.detalles
    }

    detalles_respuesta = []

    cantidad_total_entrega = Decimal("0")
    costo_total_entrega = Decimal("0")

    for producto_id in sorted(ids_productos):
        entrada = entradas_por_producto[
            producto_id
        ]

        producto = productos[
            producto_id
        ]

        cantidad_solicitada = (
            entrada.cantidad
        )

        # -------------------------------------------------
        # BLOQUEAR STOCK
        # -------------------------------------------------

        stock = db.scalar(
            select(StockAlmacen)
            .where(
                StockAlmacen.almacen_id == almacen.id,
                StockAlmacen.producto_id == producto.id,
            )
            .with_for_update()
        )

        if stock is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"No existe registro de stock "
                    f"para {producto.codigo}."
                ),
            )

        stock_anterior = stock.cantidad

        disponible_real = (
            stock.cantidad
            - stock.reservado
        )

        if disponible_real < cantidad_solicitada:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Stock insuficiente para "
                    f"{producto.codigo}. "
                    f"Disponible: {disponible_real}. "
                    f"Solicitado: {cantidad_solicitada}."
                ),
            )

        # -------------------------------------------------
        # OBTENER Y BLOQUEAR LOTES FIFO
        # -------------------------------------------------

        lotes = db.scalars(
            select(Lote)
            .where(
                Lote.almacen_id == almacen.id,
                Lote.producto_id == producto.id,
                Lote.cantidad_disponible > 0,
            )
            .order_by(
                Lote.fecha_entrada.asc(),
                Lote.id.asc(),
            )
            .with_for_update()
        ).all()

        saldo_lotes = sum(
            (
                lote.cantidad_disponible
                for lote in lotes
            ),
            Decimal("0"),
        )

        if saldo_lotes < cantidad_solicitada:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Inconsistencia de inventario para "
                    f"{producto.codigo}. "
                    f"Stock disponible: {disponible_real}. "
                    f"Saldo en lotes: {saldo_lotes}. "
                    f"Solicitado: {cantidad_solicitada}."
                ),
            )

        # -------------------------------------------------
        # CREAR DETALLE
        # -------------------------------------------------

        detalle = MovimientoDetalle(
            movimiento_id=movimiento.id,
            legacy_id=None,
            producto_id=producto.id,
            cantidad=cantidad_solicitada,
            descripcion_snapshot=producto.descripcion,
            marca_snapshot=producto.marca,
            unidad_snapshot=producto.unidad,
            costo_unitario=None,
            costo_total=Decimal("0"),
            metodo_valorizacion="FIFO",
            id_lote_legacy=None,
            cantidad_neta_legacy=None,
            usuario_legacy=None,
            fecha_registro_legacy=None,
            observacion_legacy=None,
        )

        db.add(detalle)
        db.flush()

        # -------------------------------------------------
        # CONSUMIR FIFO
        # -------------------------------------------------

        pendiente = cantidad_solicitada
        costo_total_detalle = Decimal("0")
        fifo_respuesta = []

        for lote in lotes:
            if pendiente <= 0:
                break

            disponible_lote = (
                lote.cantidad_disponible
            )

            if disponible_lote <= 0:
                continue

            cantidad_consumir = min(
                pendiente,
                disponible_lote,
            )

            costo_consumo = (
                cantidad_consumir
                * lote.costo_unitario
            ).quantize(
                MONEDA_4,
                rounding=ROUND_HALF_UP,
            )

            # ---------------------------------------------
            # ACTUALIZAR LOTE
            # ---------------------------------------------

            lote.cantidad_disponible = (
                lote.cantidad_disponible
                - cantidad_consumir
            )

            # ---------------------------------------------
            # REGISTRAR CONSUMO FIFO
            # ---------------------------------------------

            consumo = ConsumoFIFO(
                legacy_id=None,
                movimiento_detalle_id=detalle.id,
                lote_id=lote.id,
                cantidad_consumida=(
                    cantidad_consumir
                ),
                costo_unitario_real=(
                    lote.costo_unitario
                ),
                costo_total_real=(
                    costo_consumo
                ),
                metodo="FIFO",
            )

            db.add(consumo)
            db.flush()

            fifo_respuesta.append(
                EntregaFIFORespuesta(
                    lote_id=lote.id,
                    lote_legacy_id=lote.legacy_id,
                    fecha_entrada=lote.fecha_entrada,
                    tipo_entrada=lote.tipo_entrada,
                    cantidad_consumida=(
                        cantidad_consumir
                    ),
                    costo_unitario_real=(
                        lote.costo_unitario
                    ),
                    costo_total_real=(
                        costo_consumo
                    ),
                )
            )

            costo_total_detalle += (
                costo_consumo
            )

            pendiente -= (
                cantidad_consumir
            )

        # -------------------------------------------------
        # SEGURIDAD ADICIONAL
        # -------------------------------------------------

        if pendiente != 0:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"No fue posible completar FIFO "
                    f"para {producto.codigo}. "
                    f"Pendiente: {pendiente}."
                ),
            )

        # -------------------------------------------------
        # COSTO PROMEDIO DE LA SALIDA
        # -------------------------------------------------

        costo_unitario_promedio = (
            costo_total_detalle
            / cantidad_solicitada
        ).quantize(
            COSTO_6,
            rounding=ROUND_HALF_UP,
        )

        detalle.costo_unitario = (
            costo_unitario_promedio
        )

        detalle.costo_total = (
            costo_total_detalle
        )

        # -------------------------------------------------
        # DESCONTAR STOCK
        # -------------------------------------------------

        stock.cantidad = (
            stock.cantidad
            - cantidad_solicitada
        )

        stock_nuevo = (
            stock.cantidad
        )

        db.flush()

        # -------------------------------------------------
        # RESPUESTA DEL PRODUCTO
        # -------------------------------------------------

        detalles_respuesta.append(
            EntregaDetalleRespuesta(
                detalle_id=detalle.id,
                producto_id=producto.id,
                codigo=producto.codigo,
                descripcion=producto.descripcion,
                unidad=producto.unidad,
                cantidad=(
                    cantidad_solicitada
                ),
                costo_unitario_promedio=(
                    costo_unitario_promedio
                ),
                costo_total=(
                    costo_total_detalle
                ),
                stock_anterior=(
                    stock_anterior
                ),
                stock_nuevo=(
                    stock_nuevo
                ),
                lotes_consumidos=len(
                    fifo_respuesta
                ),
                fifo=fifo_respuesta,
            )
        )

        cantidad_total_entrega += (
            cantidad_solicitada
        )

        costo_total_entrega += (
            costo_total_detalle
        )

    # =====================================================
    # 8. FLUSH FINAL
    # =====================================================

    db.flush()

    # =====================================================
    # 9. AUDITORIA
    # =====================================================

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="REGISTRAR_ENTREGA",
        entidad="MOVIMIENTO",
        entidad_id=movimiento.id,
        detalle=(
            f"Entrega "
            f"{movimiento.numero_documento or movimiento.id}"
        ),
    )

    # =====================================================
    # 10. RESPUESTA
    # =====================================================

    return EntregaRespuesta(
        movimiento_id=movimiento.id,
        fecha=movimiento.fecha,
        tipo=movimiento.tipo,
        proyecto_id=proyecto.id,
        tipo_documento=(
            movimiento.tipo_documento
        ),
        numero_documento=(
            movimiento.numero_documento
        ),
        total_productos=len(
            detalles_respuesta
        ),
        cantidad_total=(
            cantidad_total_entrega
        ),
        costo_total=(
            costo_total_entrega
        ),
        detalles=detalles_respuesta,
    )