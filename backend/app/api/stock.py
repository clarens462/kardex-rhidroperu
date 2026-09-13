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

from app.core.dependencies import requerir_roles
from app.database.connection import get_db
from app.models.almacen import Almacen
from app.models.producto import Producto
from app.models.stock import StockAlmacen
from app.schemas.stock import (
    AlmacenStockItem,
    StockItem,
    StockListado,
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

    offset = (
        pagina - 1
    ) * limite

    stmt = (
        select(
            StockAlmacen,
            Producto,
            Almacen,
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

    items = [
        construir_stock_item(
            stock,
            producto,
            almacen_item,
        )
        for (
            stock,
            producto,
            almacen_item,
        ) in filas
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

    stock, producto, almacen_item = (
        filas[0]
    )

    return construir_stock_item(
        stock,
        producto,
        almacen_item,
    )
