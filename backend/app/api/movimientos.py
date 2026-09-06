from datetime import date
from decimal import Decimal
from collections import defaultdict

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)
from sqlalchemy import (
    func,
    or_,
    select,
)
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models.movimiento import (
    Movimiento,
    MovimientoDetalle,
)
from app.models.producto import Producto
from app.models.proyecto import Proyecto
from app.models.proveedor import Proveedor
from app.schemas.movimiento import (
    MovimientoCompleto,
    MovimientoDetalleItem,
    MovimientoListado,
    MovimientoResumen,
    FIFOAsignacion,
)
from app.models.consumo_fifo import ConsumoFIFO
from app.models.lote import Lote



router = APIRouter(
    prefix="/api/movimientos",
    tags=["Movimientos"],
)


@router.get(
    "",
    response_model=MovimientoListado,
)
def listar_movimientos(
    buscar: str | None = Query(
        default=None,
        max_length=100,
        description=(
            "Busca por numero de documento, "
            "proyecto o proveedor."
        ),
    ),
    tipo: str | None = Query(
        default=None,
        description=(
            "Filtra por ENTREGA, COMPRA "
            "o DEVOLUCION."
        ),
    ),
    fecha_desde: date | None = Query(
        default=None,
    ),
    fecha_hasta: date | None = Query(
        default=None,
    ),
    pagina: int = Query(
        default=1,
        ge=1,
    ),
    limite: int = Query(
        default=25,
        ge=1,
        le=100,
    ),
    db: Session = Depends(get_db),
):
    filtros = []

    if buscar:
        buscar = buscar.strip()

        if buscar:
            patron = f"%{buscar}%"

            filtros.append(
                or_(
                    Movimiento.numero_documento.ilike(
                        patron
                    ),
                    Proyecto.nombre.ilike(
                        patron
                    ),
                    Proveedor.razon_social.ilike(
                        patron
                    ),
                )
            )

    if tipo:
        tipo = tipo.strip().upper()

        if tipo:
            filtros.append(
                Movimiento.tipo == tipo
            )

    if fecha_desde:
        filtros.append(
            Movimiento.fecha >= fecha_desde
        )

    if fecha_hasta:
        filtros.append(
            Movimiento.fecha <= fecha_hasta
        )

    # ---------------------------------------------
    # TOTAL
    # ---------------------------------------------

    stmt_total = (
        select(
            func.count(Movimiento.id)
        )
        .select_from(Movimiento)
        .outerjoin(
            Proyecto,
            Proyecto.id
            == Movimiento.proyecto_id,
        )
        .outerjoin(
            Proveedor,
            Proveedor.id
            == Movimiento.proveedor_id,
        )
    )

    if filtros:
        stmt_total = stmt_total.where(
            *filtros
        )

    total = db.scalar(
        stmt_total
    ) or 0

    # ---------------------------------------------
    # CONSULTA PRINCIPAL
    # ---------------------------------------------

    stmt = (
        select(
            Movimiento.id,
            Movimiento.fecha,
            Movimiento.tipo,
            Proyecto.nombre.label(
                "proyecto"
            ),
            Proveedor.razon_social.label(
                "proveedor"
            ),
            Movimiento.tipo_documento,
            Movimiento.numero_documento,
            Movimiento.estado,
            Movimiento.origen,
            func.count(
                MovimientoDetalle.id
            ).label(
                "productos"
            ),
            func.coalesce(
                func.sum(
                    MovimientoDetalle.cantidad
                ),
                0,
            ).label(
                "cantidad_total"
            ),
            func.coalesce(
                func.sum(
                    MovimientoDetalle.costo_total
                ),
                0,
            ).label(
                "costo_total"
            ),
        )
        .select_from(Movimiento)
        .outerjoin(
            Proyecto,
            Proyecto.id
            == Movimiento.proyecto_id,
        )
        .outerjoin(
            Proveedor,
            Proveedor.id
            == Movimiento.proveedor_id,
        )
        .join(
            MovimientoDetalle,
            MovimientoDetalle.movimiento_id
            == Movimiento.id,
        )
    )

    if filtros:
        stmt = stmt.where(
            *filtros
        )

    stmt = (
        stmt
        .group_by(
            Movimiento.id,
            Proyecto.nombre,
            Proveedor.razon_social,
        )
        .order_by(
            Movimiento.fecha.desc(),
            Movimiento.id.desc(),
        )
        .offset(
            (pagina - 1) * limite
        )
        .limit(limite)
    )

    filas = db.execute(
        stmt
    ).all()

    items = [
        MovimientoResumen(
            id=fila.id,
            fecha=fila.fecha,
            tipo=fila.tipo,
            proyecto=fila.proyecto,
            proveedor=fila.proveedor,
            tipo_documento=(
                fila.tipo_documento
            ),
            numero_documento=(
                fila.numero_documento
            ),
            estado=fila.estado,
            origen=fila.origen,
            productos=fila.productos,
            cantidad_total=(
                fila.cantidad_total
            ),
            costo_total=(
                fila.costo_total
            ),
        )
        for fila in filas
    ]

    total_paginas = (
        (total + limite - 1)
        // limite
        if total
        else 0
    )

    return MovimientoListado(
        total=total,
        pagina=pagina,
        limite=limite,
        total_paginas=total_paginas,
        items=items,
    )

@router.get(
    "/{movimiento_id}",
    response_model=MovimientoCompleto,
)
def obtener_movimiento(
    movimiento_id: int,
    db: Session = Depends(get_db),
):
    # ---------------------------------------------
    # CABECERA
    # ---------------------------------------------

    stmt_movimiento = (
        select(
            Movimiento,
            Proyecto.nombre.label(
                "proyecto"
            ),
            Proveedor.razon_social.label(
                "proveedor"
            ),
        )
        .outerjoin(
            Proyecto,
            Proyecto.id
            == Movimiento.proyecto_id,
        )
        .outerjoin(
            Proveedor,
            Proveedor.id
            == Movimiento.proveedor_id,
        )
        .where(
            Movimiento.id
            == movimiento_id
        )
    )

    fila_movimiento = db.execute(
        stmt_movimiento
    ).first()

    if fila_movimiento is None:
        raise HTTPException(
            status_code=404,
            detail="Movimiento no encontrado.",
        )

    movimiento = fila_movimiento[0]
    proyecto = fila_movimiento.proyecto
    proveedor = fila_movimiento.proveedor

    # ---------------------------------------------
    # DETALLES DEL MOVIMIENTO
    # ---------------------------------------------

    stmt_detalles = (
        select(
            MovimientoDetalle,
            Producto.codigo,
        )
        .join(
            Producto,
            Producto.id
            == MovimientoDetalle.producto_id,
        )
        .where(
            MovimientoDetalle.movimiento_id
            == movimiento_id
        )
        .order_by(
            MovimientoDetalle.id
        )
    )

    filas_detalles = db.execute(
        stmt_detalles
    ).all()

    # ---------------------------------------------
    # TODOS LOS CONSUMOS FIFO DE ESTA OPERACION
    # ---------------------------------------------

    ids_detalles = [
        fila[0].id
        for fila in filas_detalles
    ]

    fifo_por_detalle = defaultdict(list)

    if ids_detalles:
        stmt_fifo = (
            select(
                ConsumoFIFO,
                Lote,
            )
            .join(
                Lote,
                Lote.id
                == ConsumoFIFO.lote_id,
            )
            .where(
                ConsumoFIFO.movimiento_detalle_id.in_(
                    ids_detalles
                )
            )
            .order_by(
                ConsumoFIFO.movimiento_detalle_id,
                Lote.fecha_entrada,
                Lote.id,
                ConsumoFIFO.id,
            )
        )

        filas_fifo = db.execute(
            stmt_fifo
        ).all()

        for consumo, lote in filas_fifo:
            fifo_por_detalle[
                consumo.movimiento_detalle_id
            ].append(
                FIFOAsignacion(
                    consumo_id=consumo.id,
                    legacy_id=consumo.legacy_id,
                    lote_id=lote.id,
                    lote_legacy_id=lote.legacy_id,
                    fecha_entrada=lote.fecha_entrada,
                    tipo_entrada=lote.tipo_entrada,
                    documento_lote=(
                        lote.documento_legacy
                    ),
                    cantidad_consumida=(
                        consumo.cantidad_consumida
                    ),
                    costo_unitario_real=(
                        consumo.costo_unitario_real
                    ),
                    costo_total_real=(
                        consumo.costo_total_real
                    ),
                    metodo=consumo.metodo,
                )
            )

    # ---------------------------------------------
    # CONSTRUIR RESPUESTA
    # ---------------------------------------------

    detalles = []

    cantidad_total = Decimal("0")
    costo_total = Decimal("0")

    for fila in filas_detalles:
        detalle = fila[0]
        codigo = fila.codigo

        cantidad_total += (
            detalle.cantidad
        )

        if detalle.costo_total is not None:
            costo_total += (
                detalle.costo_total
            )

        asignaciones_fifo = (
            fifo_por_detalle.get(
                detalle.id,
                [],
            )
        )

        cantidad_fifo = sum(
            (
                asignacion.cantidad_consumida
                for asignacion
                in asignaciones_fifo
            ),
            Decimal("0"),
        )

        costo_fifo_total = sum(
            (
                asignacion.costo_total_real
                for asignacion
                in asignaciones_fifo
            ),
            Decimal("0"),
        )

        detalles.append(
            MovimientoDetalleItem(
                id=detalle.id,
                legacy_id=detalle.legacy_id,
                producto_id=detalle.producto_id,
                codigo=codigo,
                descripcion=(
                    detalle.descripcion_snapshot
                ),
                marca=(
                    detalle.marca_snapshot
                ),
                unidad=(
                    detalle.unidad_snapshot
                ),
                cantidad=detalle.cantidad,
                costo_unitario=(
                    detalle.costo_unitario
                ),
                costo_total=(
                    detalle.costo_total
                ),
                metodo_valorizacion=(
                    detalle.metodo_valorizacion
                ),
                cantidad_fifo=cantidad_fifo,
                costo_fifo_total=(
                    costo_fifo_total
                ),
                fifo=asignaciones_fifo,
            )
        )

    return MovimientoCompleto(
        id=movimiento.id,
        fecha=movimiento.fecha,
        tipo=movimiento.tipo,
        proyecto=proyecto,
        proveedor=proveedor,
        tipo_documento=(
            movimiento.tipo_documento
        ),
        numero_documento=(
            movimiento.numero_documento
        ),
        observacion=movimiento.observacion,
        estado=movimiento.estado,
        origen=movimiento.origen,
        usuario_legacy=(
            movimiento.usuario_legacy
        ),
        fecha_registro_legacy=(
            movimiento.fecha_registro_legacy
        ),
        productos=len(detalles),
        cantidad_total=cantidad_total,
        costo_total=costo_total,
        detalles=detalles,
    )