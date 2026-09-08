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
from app.models.producto import Producto
from app.models.stock import StockAlmacen
from app.schemas.stock import (
    StockItem,
    StockListado,
)
from app.core.dependencies import requerir_roles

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
    solo_disponibles: bool = Query(
        default=False,
        description=(
            "Muestra solo productos con stock disponible."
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

    # -------------------------------------------------
    # BUSQUEDA GENERAL
    # -------------------------------------------------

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

    # -------------------------------------------------
    # FILTRO POR MARCA
    # -------------------------------------------------

    if marca:
        marca = marca.strip()

        if marca:
            filtros.append(
                Producto.marca.ilike(
                    f"%{marca}%"
                )
            )

    # -------------------------------------------------
    # SOLO PRODUCTOS DISPONIBLES
    # -------------------------------------------------

    if solo_disponibles:
        filtros.append(
            (
                StockAlmacen.cantidad
                - StockAlmacen.reservado
            )
            > 0
        )

    # -------------------------------------------------
    # TOTAL DE REGISTROS
    # -------------------------------------------------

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
    )

    if filtros:
        stmt_total = stmt_total.where(
            *filtros
        )

    total = (
        db.scalar(
            stmt_total
        )
        or 0
    )

    # -------------------------------------------------
    # PAGINACION
    # -------------------------------------------------

    offset = (
        pagina - 1
    ) * limite

    stmt = (
        select(
            StockAlmacen,
            Producto,
        )
        .join(
            Producto,
            Producto.id
            == StockAlmacen.producto_id,
        )
    )

    if filtros:
        stmt = stmt.where(
            *filtros
        )

    stmt = (
        stmt
        .order_by(
            Producto.codigo
        )
        .offset(offset)
        .limit(limite)
    )

    filas = db.execute(
        stmt
    ).all()

    items = [
        StockItem(
            stock_id=stock.id,
            producto_id=producto.id,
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
        )
        for stock, producto in filas
    ]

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
        items=items,
    )


@router.get(
    "/{producto_id}",
    response_model=StockItem,
)
def obtener_stock(
    producto_id: int,
    db: Session = Depends(get_db),
):
    stmt = (
        select(
            StockAlmacen,
            Producto,
        )
        .join(
            Producto,
            Producto.id
            == StockAlmacen.producto_id,
        )
        .where(
            StockAlmacen.producto_id
            == producto_id
        )
    )

    fila = db.execute(
        stmt
    ).first()

    if fila is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "Producto no encontrado en stock."
            ),
        )

    stock, producto = fila

    return StockItem(
        stock_id=stock.id,
        producto_id=producto.id,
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
    )