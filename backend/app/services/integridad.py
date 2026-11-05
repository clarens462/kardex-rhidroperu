from collections import defaultdict
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.consumo_fifo import ConsumoFIFO
from app.models.lote import Lote
from app.models.movimiento import Movimiento, MovimientoDetalle
from app.models.producto import Producto
from app.models.stock import StockAlmacen
from app.services.proyecto_scope import contexto_sesion_verificado
from app.schemas.integridad import (
    ProblemaIntegridad,
    ResultadoIntegridad,
)


TOLERANCIA = Decimal("0.0001")

# Operaciones que deben tener trazabilidad FIFO completa.
TIPOS_SALIDA_FIFO = (
    "ENTREGA",
    "AJUSTE_NEGATIVO",
)


def validar_integridad_kardex(
    db: Session,
) -> ResultadoIntegridad:
    """
    Valida la consistencia interna del Kardex.

    Comprueba:

    1. Stock = suma de lotes disponibles.
    2. Cantidades validas en lotes.
    3. Cantidades validas en stock.
    4. Salidas FIFO = suma de consumos FIFO.
    5. Costo de salida = suma de costos FIFO.
    6. Producto del detalle = producto del lote consumido.
    7. Cantidad inicial del lote - consumos = disponible.

    Las operaciones que consumen FIFO son:
    - ENTREGA
    - AJUSTE_NEGATIVO
    """

    # Also consumed by inventory closure; its caller owns the capability.
    # Never run this business aggregate in an unbound/global ORM session.
    contexto_sesion_verificado(db)
    problemas: list[ProblemaIntegridad] = []

    diferencias_stock_lotes = 0
    lotes_invalidos = 0
    stocks_invalidos = 0

    # Conservamos este nombre porque ya forma parte
    # del schema y de la API existente.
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
    #
    # Se agrupa por almacen + producto.
    # Esto es mas robusto que agrupar solamente
    # por producto si en el futuro existen
    # multiples almacenes.
    # =====================================================

    lotes_por_stock = defaultdict(
        lambda: Decimal("0")
    )

    filas_lotes_stock = db.execute(
        select(
            Lote.almacen_id,
            Lote.producto_id,
            func.sum(Lote.cantidad_disponible),
        )
        .group_by(
            Lote.almacen_id,
            Lote.producto_id,
        )
    ).all()

    for (
        almacen_id,
        producto_id,
        cantidad,
    ) in filas_lotes_stock:

        lotes_por_stock[
            (
                almacen_id,
                producto_id,
            )
        ] = (
            cantidad
            or Decimal("0")
        )

    stocks = db.scalars(
        select(StockAlmacen)
    ).all()

    for stock in stocks:

        saldo_lotes = lotes_por_stock[
            (
                stock.almacen_id,
                stock.producto_id,
            )
        ]

        diferencia = abs(
            stock.cantidad
            - saldo_lotes
        )

        if diferencia > TOLERANCIA:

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
                        else str(
                            stock.producto_id
                        )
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
                        f"Inicial="
                        f"{lote.cantidad_inicial}; "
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
                        else str(
                            stock.producto_id
                        )
                    ),
                    detalle=(
                        f"Cantidad="
                        f"{stock.cantidad}; "
                        f"Reservado="
                        f"{stock.reservado}"
                    ),
                )
            )

    # =====================================================
    # 4. AGRUPAR CONSUMOS FIFO
    # =====================================================

    consumos_por_detalle = defaultdict(
        list
    )

    consumos_por_lote = defaultdict(
        lambda: Decimal("0")
    )

    consumos = db.scalars(
        select(ConsumoFIFO)
    ).all()

    # La anulación conserva sus consumos como historia y repone los lotes:
    # solo descuentan del saldo los consumos de movimientos vigentes.
    detalles_anulados = set(
        db.scalars(
            select(MovimientoDetalle.id)
            .join(
                Movimiento,
                Movimiento.id
                == MovimientoDetalle.movimiento_id,
            )
            .where(
                Movimiento.estado == "ANULADO"
            )
        )
    )

    for consumo in consumos:

        consumos_por_detalle[
            consumo.movimiento_detalle_id
        ].append(
            consumo
        )

        if (
            consumo.movimiento_detalle_id
            not in detalles_anulados
        ):
            consumos_por_lote[
                consumo.lote_id
            ] += consumo.cantidad_consumida

    # =====================================================
    # 5. SALIDAS FIFO = CONSUMOS FIFO
    # =====================================================
    #
    # Actualmente:
    #
    # - ENTREGA
    # - AJUSTE_NEGATIVO
    #
    # Ambas operaciones deben cumplir:
    #
    # cantidad detalle
    # =
    # suma cantidad_consumida FIFO
    #
    # y
    #
    # costo_total detalle
    # =
    # suma costo_total_real FIFO
    # =====================================================

    filas_salida_fifo = db.execute(
        select(
            MovimientoDetalle,
            Movimiento.numero_documento,
            Movimiento.tipo,
        )
        .join(
            Movimiento,
            Movimiento.id
            == MovimientoDetalle.movimiento_id,
        )
        .where(
            Movimiento.tipo.in_(
                TIPOS_SALIDA_FIFO
            )
        )
    ).all()

    for (
        detalle,
        documento,
        tipo_movimiento,
    ) in filas_salida_fifo:

        consumos_detalle = (
            consumos_por_detalle.get(
                detalle.id,
                [],
            )
        )

        cantidad_fifo = sum(
            (
                consumo.cantidad_consumida
                for consumo
                in consumos_detalle
            ),
            Decimal("0"),
        )

        costo_fifo = sum(
            (
                consumo.costo_total_real
                for consumo
                in consumos_detalle
            ),
            Decimal("0"),
        )

        # ---------------------------------------------
        # CANTIDAD FIFO
        # ---------------------------------------------

        diferencia_cantidad = abs(
            detalle.cantidad
            - cantidad_fifo
        )

        if (
            diferencia_cantidad
            > TOLERANCIA
        ):

            entregas_fifo_incompletas += 1

            problemas.append(
                ProblemaIntegridad(
                    tipo="CANTIDAD_FIFO",
                    referencia=(
                        detalle.legacy_id
                        or str(detalle.id)
                    ),
                    detalle=(
                        f"Tipo={tipo_movimiento}; "
                        f"Documento={documento}; "
                        f"Salida="
                        f"{detalle.cantidad}; "
                        f"FIFO="
                        f"{cantidad_fifo}"
                    ),
                )
            )

        # ---------------------------------------------
        # COSTO FIFO
        # ---------------------------------------------

        if (
            detalle.costo_total
            is not None
        ):

            diferencia_costo = abs(
                detalle.costo_total
                - costo_fifo
            )

            if (
                diferencia_costo
                > TOLERANCIA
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
                            f"Tipo="
                            f"{tipo_movimiento}; "
                            f"Documento="
                            f"{documento}; "
                            f"Costo detalle="
                            f"{detalle.costo_total}; "
                            f"Costo FIFO="
                            f"{costo_fifo}"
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

    for (
        consumo,
        detalle,
        lote,
    ) in filas_fifo:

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
    # 7. CANTIDAD INICIAL - CONSUMIDO = DISPONIBLE
    # =====================================================

    for lote in lotes:

        consumido = (
            consumos_por_lote[
                lote.id
            ]
        )

        # El lote de un ingreso anulado queda en cero; un consumo vigente
        # sobre él se sigue viendo como diferencia.
        saldo_calculado = (
            (
                Decimal("0")
                if lote.movimiento_detalle_origen_id
                in detalles_anulados
                else lote.cantidad_inicial
            )
            - consumido
        )

        diferencia_lote = abs(
            saldo_calculado
            - lote.cantidad_disponible
        )

        if (
            diferencia_lote
            > TOLERANCIA
        ):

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
                        f"Consumido="
                        f"{consumido}; "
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

    estado = (
        "OK"
        if total_problemas == 0
        else "ERROR"
    )

    return ResultadoIntegridad(
        estado=estado,
        productos_stock=productos_stock,
        lotes=total_lotes,
        movimientos=total_movimientos,
        detalles=total_detalles,
        consumos_fifo=total_fifo,
        diferencias_stock_lotes=(
            diferencias_stock_lotes
        ),
        lotes_invalidos=(
            lotes_invalidos
        ),
        stocks_invalidos=(
            stocks_invalidos
        ),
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
        total_problemas=(
            total_problemas
        ),
        problemas=(
            problemas
        ),
    )
