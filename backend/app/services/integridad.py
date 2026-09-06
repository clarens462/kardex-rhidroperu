from collections import defaultdict
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.consumo_fifo import ConsumoFIFO
from app.models.lote import Lote
from app.models.movimiento import Movimiento, MovimientoDetalle
from app.models.producto import Producto
from app.models.stock import StockAlmacen
from app.schemas.integridad import (
    ProblemaIntegridad,
    ResultadoIntegridad,
)


TOLERANCIA = Decimal("0.0001")


def validar_integridad_kardex(
    db: Session,
) -> ResultadoIntegridad:

    problemas: list[ProblemaIntegridad] = []

    diferencias_stock_lotes = 0
    lotes_invalidos = 0
    stocks_invalidos = 0
    entregas_fifo_incompletas = 0
    costos_fifo_inconsistentes = 0
    lotes_fifo_inconsistentes = 0
    productos_fifo_inconsistentes = 0

    # =====================================================
    # CONTEOS
    # =====================================================

    productos_stock = (
        db.scalar(
            select(func.count())
            .select_from(StockAlmacen)
        )
        or 0
    )

    total_lotes = (
        db.scalar(
            select(func.count())
            .select_from(Lote)
        )
        or 0
    )

    total_movimientos = (
        db.scalar(
            select(func.count())
            .select_from(Movimiento)
        )
        or 0
    )

    total_detalles = (
        db.scalar(
            select(func.count())
            .select_from(MovimientoDetalle)
        )
        or 0
    )

    total_fifo = (
        db.scalar(
            select(func.count())
            .select_from(ConsumoFIFO)
        )
        or 0
    )

    # =====================================================
    # 1. STOCK = SUMA DE LOTES DISPONIBLES
    # =====================================================

    lotes_por_producto = defaultdict(
        lambda: Decimal("0")
    )

    for producto_id, cantidad in db.execute(
        select(
            Lote.producto_id,
            func.sum(Lote.cantidad_disponible),
        )
        .group_by(Lote.producto_id)
    ).all():
        lotes_por_producto[producto_id] = (
            cantidad or Decimal("0")
        )

    stocks = db.scalars(
        select(StockAlmacen)
    ).all()

    for stock in stocks:
        saldo_lotes = lotes_por_producto[
            stock.producto_id
        ]

        if abs(
            stock.cantidad - saldo_lotes
        ) > TOLERANCIA:

            diferencias_stock_lotes += 1

            producto = db.get(
                Producto,
                stock.producto_id,
            )

            problemas.append(
                ProblemaIntegridad(
                    tipo="STOCK_VS_LOTES",
                    referencia=(
                        producto.codigo
                        if producto
                        else str(stock.producto_id)
                    ),
                    detalle=(
                        f"Stock={stock.cantidad}; "
                        f"Lotes={saldo_lotes}"
                    ),
                )
            )

    # =====================================================
    # 2. LOTES INVALIDOS
    # =====================================================

    lotes = db.scalars(
        select(Lote)
    ).all()

    for lote in lotes:
        if (
            lote.cantidad_inicial < 0
            or lote.cantidad_disponible < 0
            or lote.cantidad_disponible
            > lote.cantidad_inicial
        ):
            lotes_invalidos += 1

            problemas.append(
                ProblemaIntegridad(
                    tipo="LOTE_INVALIDO",
                    referencia=(
                        lote.legacy_id
                        or str(lote.id)
                    ),
                    detalle=(
                        f"Inicial={lote.cantidad_inicial}; "
                        f"Disponible="
                        f"{lote.cantidad_disponible}"
                    ),
                )
            )

    # =====================================================
    # 3. STOCKS INVALIDOS
    # =====================================================

    for stock in stocks:
        if (
            stock.cantidad < 0
            or stock.reservado < 0
            or stock.reservado
            > stock.cantidad
        ):
            stocks_invalidos += 1

            producto = db.get(
                Producto,
                stock.producto_id,
            )

            problemas.append(
                ProblemaIntegridad(
                    tipo="STOCK_INVALIDO",
                    referencia=(
                        producto.codigo
                        if producto
                        else str(stock.producto_id)
                    ),
                    detalle=(
                        f"Cantidad={stock.cantidad}; "
                        f"Reservado={stock.reservado}"
                    ),
                )
            )

    # =====================================================
    # 4. AGRUPAR CONSUMOS FIFO
    # =====================================================

    consumos_por_detalle = defaultdict(list)
    consumos_por_lote = defaultdict(
        lambda: Decimal("0")
    )

    consumos = db.scalars(
        select(ConsumoFIFO)
    ).all()

    for consumo in consumos:
        consumos_por_detalle[
            consumo.movimiento_detalle_id
        ].append(consumo)

        consumos_por_lote[
            consumo.lote_id
        ] += consumo.cantidad_consumida

    # =====================================================
    # 5. ENTREGAS = CONSUMOS FIFO
    # =====================================================

    filas_entrega = db.execute(
        select(
            MovimientoDetalle,
            Movimiento.numero_documento,
        )
        .join(
            Movimiento,
            Movimiento.id
            == MovimientoDetalle.movimiento_id,
        )
        .where(
            Movimiento.tipo == "ENTREGA"
        )
    ).all()

    for detalle, documento in filas_entrega:
        consumos_detalle = consumos_por_detalle.get(
            detalle.id,
            [],
        )

        cantidad_fifo = sum(
            (
                consumo.cantidad_consumida
                for consumo in consumos_detalle
            ),
            Decimal("0"),
        )

        costo_fifo = sum(
            (
                consumo.costo_total_real
                for consumo in consumos_detalle
            ),
            Decimal("0"),
        )

        if abs(
            detalle.cantidad - cantidad_fifo
        ) > TOLERANCIA:

            entregas_fifo_incompletas += 1

            problemas.append(
                ProblemaIntegridad(
                    tipo="CANTIDAD_FIFO",
                    referencia=(
                        detalle.legacy_id
                        or str(detalle.id)
                    ),
                    detalle=(
                        f"Documento={documento}; "
                        f"Salida={detalle.cantidad}; "
                        f"FIFO={cantidad_fifo}"
                    ),
                )
            )

        if (
            detalle.costo_total is not None
            and abs(
                detalle.costo_total
                - costo_fifo
            ) > TOLERANCIA
        ):
            costos_fifo_inconsistentes += 1

            problemas.append(
                ProblemaIntegridad(
                    tipo="COSTO_FIFO",
                    referencia=(
                        detalle.legacy_id
                        or str(detalle.id)
                    ),
                    detalle=(
                        f"Documento={documento}; "
                        f"Costo detalle="
                        f"{detalle.costo_total}; "
                        f"Costo FIFO={costo_fifo}"
                    ),
                )
            )

    # =====================================================
    # 6. PRODUCTO DEL LOTE = PRODUCTO DE LA SALIDA
    # =====================================================

    filas_fifo = db.execute(
        select(
            ConsumoFIFO,
            MovimientoDetalle,
            Lote,
        )
        .join(
            MovimientoDetalle,
            MovimientoDetalle.id
            == ConsumoFIFO.movimiento_detalle_id,
        )
        .join(
            Lote,
            Lote.id
            == ConsumoFIFO.lote_id,
        )
    ).all()

    for consumo, detalle, lote in filas_fifo:
        if (
            detalle.producto_id
            != lote.producto_id
        ):
            productos_fifo_inconsistentes += 1

            problemas.append(
                ProblemaIntegridad(
                    tipo="PRODUCTO_FIFO",
                    referencia=(
                        consumo.legacy_id
                        or str(consumo.id)
                    ),
                    detalle=(
                        f"Producto salida="
                        f"{detalle.producto_id}; "
                        f"Producto lote="
                        f"{lote.producto_id}"
                    ),
                )
            )

    # =====================================================
    # 7. INICIAL - CONSUMIDO = DISPONIBLE
    # =====================================================

    for lote in lotes:
        consumido = consumos_por_lote[
            lote.id
        ]

        saldo_calculado = (
            lote.cantidad_inicial
            - consumido
        )

        if abs(
            saldo_calculado
            - lote.cantidad_disponible
        ) > TOLERANCIA:

            lotes_fifo_inconsistentes += 1

            problemas.append(
                ProblemaIntegridad(
                    tipo="SALDO_LOTE_FIFO",
                    referencia=(
                        lote.legacy_id
                        or str(lote.id)
                    ),
                    detalle=(
                        f"Inicial="
                        f"{lote.cantidad_inicial}; "
                        f"Consumido={consumido}; "
                        f"Calculado="
                        f"{saldo_calculado}; "
                        f"Disponible BD="
                        f"{lote.cantidad_disponible}"
                    ),
                )
            )

    # =====================================================
    # RESULTADO
    # =====================================================

    total_problemas = (
        diferencias_stock_lotes
        + lotes_invalidos
        + stocks_invalidos
        + entregas_fifo_incompletas
        + costos_fifo_inconsistentes
        + lotes_fifo_inconsistentes
        + productos_fifo_inconsistentes
    )

    return ResultadoIntegridad(
        estado=(
            "OK"
            if total_problemas == 0
            else "ERROR"
        ),
        productos_stock=productos_stock,
        lotes=total_lotes,
        movimientos=total_movimientos,
        detalles=total_detalles,
        consumos_fifo=total_fifo,
        diferencias_stock_lotes=(
            diferencias_stock_lotes
        ),
        lotes_invalidos=lotes_invalidos,
        stocks_invalidos=stocks_invalidos,
        entregas_fifo_incompletas=(
            entregas_fifo_incompletas
        ),
        costos_fifo_inconsistentes=(
            costos_fifo_inconsistentes
        ),
        lotes_fifo_inconsistentes=(
            lotes_fifo_inconsistentes
        ),
        productos_fifo_inconsistentes=(
            productos_fifo_inconsistentes
        ),
        total_problemas=total_problemas,
        problemas=problemas,
    )