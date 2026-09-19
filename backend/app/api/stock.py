from decimal import Decimal

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)
from sqlalchemy import (
    case,
    func,
    or_,
    select,
)
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_roles
from app.database.connection import get_db
from app.models.almacen import Almacen
from app.models.lote import Lote
from app.models.producto import Producto
from app.models.stock import StockAlmacen
from app.schemas.stock import (
    AlmacenStockItem,
    StockItem,
    StockListado,
    StockMinimoActualizar,
)


router = APIRouter(
    prefix="/api/stock",
    tags=["Stock"],
    dependencies=[
        Depends(
            requerir_roles(
                "ADMIN",
                "ALMACEN",
                "CONSULTA",
            )
        )
    ],
)


def construir_stock_item(
    stock: StockAlmacen,
    producto: Producto,
    almacen: Almacen,
    costo_promedio_actual: Decimal = Decimal("0"),
    valor_stock: Decimal = Decimal("0"),
) -> StockItem:
    return StockItem(
        stock_id=stock.id,
        producto_id=producto.id,
        almacen_id=almacen.id,
        almacen_codigo=almacen.codigo,
        almacen_nombre=almacen.nombre,
        codigo=producto.codigo,
        descripcion=producto.descripcion,
        marca=producto.marca,
        unidad=producto.unidad,
        cantidad=stock.cantidad,
        reservado=stock.reservado,
        disponible=(
            stock.cantidad
            - stock.reservado
        ),
        costo_promedio_actual=(
            costo_promedio_actual
        ),
        valor_stock=valor_stock,
        stock_minimo=stock.stock_minimo,
        estado_stock=(
            "AGOTADO"
            if stock.cantidad <= 0
            else (
                "BAJO_MINIMO"
                if (
                    stock.stock_minimo > 0
                    and stock.cantidad
                    <= stock.stock_minimo
                )
                else "OK"
            )
        ),
        faltante_minimo=(
            stock.stock_minimo
            - stock.cantidad
            if (
                stock.stock_minimo > 0
                and stock.cantidad
                < stock.stock_minimo
            )
            else Decimal("0")
        ),
    )


def subconsulta_valorizacion_lotes():
    # Valor contable del stock fisico actual.
    # Se calcula con lotes que conservan saldo.
    return (
        select(
            Lote.almacen_id.label(
                "almacen_id"
            ),
            Lote.producto_id.label(
                "producto_id"
            ),
            func.coalesce(
                func.sum(
                    Lote.cantidad_disponible
                ),
                0,
            ).label(
                "cantidad_lotes"
            ),
            func.coalesce(
                func.sum(
                    Lote.cantidad_disponible
                    * Lote.costo_unitario
                ),
                0,
            ).label(
                "valor_stock"
            ),
        )
        .group_by(
            Lote.almacen_id,
            Lote.producto_id,
        )
        .subquery()
    )


@router.get(
    "/almacenes",
    response_model=list[AlmacenStockItem],
)
def listar_almacenes_stock(
    db: Session = Depends(get_db),
):
    stmt = (
        select(Almacen)
        .join(
            StockAlmacen,
            StockAlmacen.almacen_id
            == Almacen.id,
        )
        .distinct()
        .order_by(
            Almacen.codigo
        )
    )

    almacenes = (
        db.scalars(stmt)
        .all()
    )

    return [
        AlmacenStockItem(
            id=item.id,
            codigo=item.codigo,
            nombre=item.nombre,
        )
        for item in almacenes
    ]


@router.get(
    "",
    response_model=StockListado,
)
def listar_stock(
    buscar: str | None = Query(
        default=None,
        max_length=100,
        description=(
            "Busca por codigo, descripcion o marca."
        ),
    ),
    marca: str | None = Query(
        default=None,
        max_length=100,
        description="Filtra por marca.",
    ),
    almacen: str | None = Query(
        default=None,
        max_length=20,
        description=(
            "Filtra por codigo de almacen."
        ),
    ),
    solo_disponibles: bool = Query(
        default=False,
        description=(
            "Muestra solo productos con stock disponible."
        ),
    ),
    solo_bajo_minimo: bool = Query(
        default=False,
        description=(
            "Muestra solo productos con stock minimo "
            "configurado y cantidad actual menor o "
            "igual al stock minimo."
        ),
    ),
    solo_activos: bool = Query(
        default=False,
        description=(
            "Muestra solo productos activos."
        ),
    ),
    pagina: int = Query(
        default=1,
        ge=1,
        description="Numero de pagina.",
    ),
    limite: int = Query(
        default=25,
        ge=1,
        le=100,
        description=(
            "Cantidad de registros por pagina."
        ),
    ),
    db: Session = Depends(get_db),
):
    filtros = []

    valorizacion_lotes = (
        subconsulta_valorizacion_lotes()
    )

    if solo_activos:
        filtros.append(
            Producto.activo.is_(True)
        )

    if buscar:
        buscar = buscar.strip()

        if buscar:
            patron = f"%{buscar}%"

            filtros.append(
                or_(
                    Producto.codigo.ilike(patron),
                    Producto.descripcion.ilike(patron),
                    Producto.marca.ilike(patron),
                )
            )

    if marca:
        marca = marca.strip()

        if marca:
            filtros.append(
                Producto.marca.ilike(
                    f"%{marca}%"
                )
            )

    if almacen:
        almacen = almacen.strip()

        if almacen:
            filtros.append(
                func.upper(
                    Almacen.codigo
                )
                == almacen.upper()
            )

    if solo_disponibles:
        filtros.append(
            (
                StockAlmacen.cantidad
                - StockAlmacen.reservado
            )
            > 0
        )

    if solo_bajo_minimo:
        filtros.extend(
            [
                StockAlmacen.stock_minimo > 0,
                StockAlmacen.cantidad
                <= StockAlmacen.stock_minimo,
            ]
        )

    stmt_total = (
        select(
            func.count()
        )
        .select_from(
            StockAlmacen
        )
        .join(
            Producto,
            Producto.id
            == StockAlmacen.producto_id,
        )
        .join(
            Almacen,
            Almacen.id
            == StockAlmacen.almacen_id,
        )
    )

    if filtros:
        stmt_total = (
            stmt_total
            .where(*filtros)
        )

    total = (
        db.scalar(stmt_total)
        or 0
    )

    disponible_expr = (
        StockAlmacen.cantidad
        - StockAlmacen.reservado
    )

    stmt_resumen = (
        select(
            func.coalesce(
                func.sum(
                    StockAlmacen.cantidad
                ),
                0,
            ).label(
                "cantidad_total"
            ),
            func.coalesce(
                func.sum(
                    StockAlmacen.reservado
                ),
                0,
            ).label(
                "reservado_total"
            ),
            func.coalesce(
                func.sum(
                    disponible_expr
                ),
                0,
            ).label(
                "disponible_total"
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            disponible_expr > 0,
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label(
                "con_disponibilidad"
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            disponible_expr <= 0,
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label(
                "sin_disponibilidad"
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (
                                StockAlmacen.stock_minimo > 0
                            )
                            & (
                                StockAlmacen.cantidad
                                <= StockAlmacen.stock_minimo
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label(
                "productos_bajo_minimo"
            ),
            func.coalesce(
                func.sum(
                    func.coalesce(
                        valorizacion_lotes.c.valor_stock,
                        0,
                    )
                ),
                0,
            ).label(
                "valor_inventario"
            ),
        )
        .select_from(
            StockAlmacen
        )
        .join(
            Producto,
            Producto.id
            == StockAlmacen.producto_id,
        )
        .join(
            Almacen,
            Almacen.id
            == StockAlmacen.almacen_id,
        )
        .outerjoin(
            valorizacion_lotes,
            (
                valorizacion_lotes.c.almacen_id
                == StockAlmacen.almacen_id
            )
            & (
                valorizacion_lotes.c.producto_id
                == StockAlmacen.producto_id
            ),
        )
    )

    if filtros:
        stmt_resumen = (
            stmt_resumen
            .where(*filtros)
        )

    resumen = db.execute(
        stmt_resumen
    ).one()

    offset = (
        pagina - 1
    ) * limite

    stmt = (
        select(
            StockAlmacen,
            Producto,
            Almacen,
            func.coalesce(
                valorizacion_lotes.c.cantidad_lotes,
                0,
            ).label(
                "cantidad_lotes"
            ),
            func.coalesce(
                valorizacion_lotes.c.valor_stock,
                0,
            ).label(
                "valor_stock"
            ),
        )
        .join(
            Producto,
            Producto.id
            == StockAlmacen.producto_id,
        )
        .join(
            Almacen,
            Almacen.id
            == StockAlmacen.almacen_id,
        )
        .outerjoin(
            valorizacion_lotes,
            (
                valorizacion_lotes.c.almacen_id
                == StockAlmacen.almacen_id
            )
            & (
                valorizacion_lotes.c.producto_id
                == StockAlmacen.producto_id
            ),
        )
    )

    if filtros:
        stmt = (
            stmt
            .where(*filtros)
        )

    stmt = (
        stmt
        .order_by(
            Almacen.codigo,
            Producto.codigo,
        )
        .offset(offset)
        .limit(limite)
    )

    filas = (
        db.execute(stmt)
        .all()
    )

    items = []

    for (
        stock,
        producto,
        almacen_item,
        cantidad_lotes,
        valor_stock,
    ) in filas:
        cantidad_lotes = (
            cantidad_lotes
            or Decimal("0")
        )

        valor_stock = (
            valor_stock
            or Decimal("0")
        )

        costo_promedio_actual = (
            valor_stock
            / cantidad_lotes
            if cantidad_lotes > 0
            else Decimal("0")
        )

        items.append(
            construir_stock_item(
                stock,
                producto,
                almacen_item,
                costo_promedio_actual=(
                    costo_promedio_actual
                ),
                valor_stock=valor_stock,
            )
        )

    total_paginas = (
        (total + limite - 1)
        // limite
        if total > 0
        else 0
    )

    return StockListado(
        total=total,
        pagina=pagina,
        limite=limite,
        total_paginas=total_paginas,
        valor_inventario=(
            resumen.valor_inventario
            or Decimal("0")
        ),
        cantidad_total=(
            resumen.cantidad_total
            or Decimal("0")
        ),
        reservado_total=(
            resumen.reservado_total
            or Decimal("0")
        ),
        disponible_total=(
            resumen.disponible_total
            or Decimal("0")
        ),
        registros_con_disponibilidad=int(
            resumen.con_disponibilidad
            or 0
        ),
        registros_sin_disponibilidad=int(
            resumen.sin_disponibilidad
            or 0
        ),
        productos_bajo_minimo=int(
            resumen.productos_bajo_minimo
            or 0
        ),
        items=items,
    )


@router.patch(
    "/{stock_id}/minimo",
    response_model=StockItem,
    dependencies=[],
)
def actualizar_stock_minimo(
    stock_id: int,
    datos: StockMinimoActualizar,
    db: Session = Depends(get_db),
    usuario=Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
        )
    ),
):
    if datos.stock_minimo < 0:
        raise HTTPException(
            status_code=400,
            detail=(
                "El stock minimo no puede ser negativo."
            ),
        )

    stock = db.scalar(
        select(StockAlmacen)
        .where(
            StockAlmacen.id == stock_id
        )
        .with_for_update()
    )

    if stock is None:
        raise HTTPException(
            status_code=404,
            detail="Registro de stock no encontrado.",
        )

    stock.stock_minimo = datos.stock_minimo
    db.commit()
    db.refresh(stock)

    valorizacion_lotes = (
        subconsulta_valorizacion_lotes()
    )

    fila = db.execute(
        select(
            StockAlmacen,
            Producto,
            Almacen,
            func.coalesce(
                valorizacion_lotes.c.cantidad_lotes,
                0,
            ).label(
                "cantidad_lotes"
            ),
            func.coalesce(
                valorizacion_lotes.c.valor_stock,
                0,
            ).label(
                "valor_stock"
            ),
        )
        .join(
            Producto,
            Producto.id
            == StockAlmacen.producto_id,
        )
        .join(
            Almacen,
            Almacen.id
            == StockAlmacen.almacen_id,
        )
        .outerjoin(
            valorizacion_lotes,
            (
                valorizacion_lotes.c.almacen_id
                == StockAlmacen.almacen_id
            )
            & (
                valorizacion_lotes.c.producto_id
                == StockAlmacen.producto_id
            ),
        )
        .where(
            StockAlmacen.id == stock_id
        )
    ).one()

    (
        stock_item,
        producto,
        almacen_item,
        cantidad_lotes,
        valor_stock,
    ) = fila

    cantidad_lotes = (
        cantidad_lotes
        or Decimal("0")
    )
    valor_stock = (
        valor_stock
        or Decimal("0")
    )

    costo_promedio_actual = (
        valor_stock / cantidad_lotes
        if cantidad_lotes > 0
        else Decimal("0")
    )

    return construir_stock_item(
        stock_item,
        producto,
        almacen_item,
        costo_promedio_actual=(
            costo_promedio_actual
        ),
        valor_stock=valor_stock,
    )


@router.get(
    "/{producto_id}",
    response_model=StockItem,
)
def obtener_stock(
    producto_id: int,
    almacen: str | None = Query(
        default=None,
        max_length=20,
        description=(
            "Codigo del almacen."
        ),
    ),
    db: Session = Depends(get_db),
):
    filtros = [
        StockAlmacen.producto_id
        == producto_id
    ]

    valorizacion_lotes = (
        subconsulta_valorizacion_lotes()
    )

    if almacen:
        almacen = almacen.strip()

        if almacen:
            filtros.append(
                func.upper(
                    Almacen.codigo
                )
                == almacen.upper()
            )

    stmt = (
        select(
            StockAlmacen,
            Producto,
            Almacen,
            func.coalesce(
                valorizacion_lotes.c.cantidad_lotes,
                0,
            ).label(
                "cantidad_lotes"
            ),
            func.coalesce(
                valorizacion_lotes.c.valor_stock,
                0,
            ).label(
                "valor_stock"
            ),
        )
        .join(
            Producto,
            Producto.id
            == StockAlmacen.producto_id,
        )
        .join(
            Almacen,
            Almacen.id
            == StockAlmacen.almacen_id,
        )
        .outerjoin(
            valorizacion_lotes,
            (
                valorizacion_lotes.c.almacen_id
                == StockAlmacen.almacen_id
            )
            & (
                valorizacion_lotes.c.producto_id
                == StockAlmacen.producto_id
            ),
        )
        .where(*filtros)
        .order_by(
            Almacen.codigo
        )
        .limit(2)
    )

    filas = (
        db.execute(stmt)
        .all()
    )

    if not filas:
        raise HTTPException(
            status_code=404,
            detail=(
                "Producto no encontrado "
                "en stock."
            ),
        )

    if (
        not almacen
        and len(filas) > 1
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "El producto existe en mas "
                "de un almacen. Indique el "
                "parametro almacen."
            ),
        )

    (
        stock,
        producto,
        almacen_item,
        cantidad_lotes,
        valor_stock,
    ) = filas[0]

    cantidad_lotes = (
        cantidad_lotes
        or Decimal("0")
    )

    valor_stock = (
        valor_stock
        or Decimal("0")
    )

    costo_promedio_actual = (
        valor_stock
        / cantidad_lotes
        if cantidad_lotes > 0
        else Decimal("0")
    )

    return construir_stock_item(
        stock,
        producto,
        almacen_item,
        costo_promedio_actual=(
            costo_promedio_actual
        ),
        valor_stock=valor_stock,
    )
