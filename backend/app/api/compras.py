from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)
from sqlalchemy import (
    or_,
    select,
)
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_roles
from app.database.connection import get_db
from app.models.almacen import Almacen
from app.models.producto import Producto
from app.models.proveedor import Proveedor
from app.models.usuario import Usuario
from app.schemas.compra import (
    CompraAlmacenCatalogoItem,
    CompraCrear,
    CompraProductoCatalogoItem,
    CompraProveedorCatalogoItem,
    CompraRespuesta,
)
from app.services.compra import (
    ALMACENES_COMPRA_VALIDOS,
    ALMACENES_POR_ROL,
    registrar_compra,
)


router = APIRouter(
    prefix="/api/compras",
    tags=["Compras"],
)


def almacenes_permitidos(
    rol: str,
) -> set[str]:
    rol_normalizado = (
        rol.strip().upper()
    )

    if rol_normalizado == "ADMIN":
        return set(
            ALMACENES_COMPRA_VALIDOS
        )

    return set(
        ALMACENES_POR_ROL.get(
            rol_normalizado,
            set(),
        )
    )


@router.get(
    "/catalogos/almacenes",
    response_model=list[
        CompraAlmacenCatalogoItem
    ],
)
def listar_almacenes_compra(
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
            "HSE",
        )
    ),
):
    codigos = almacenes_permitidos(
        usuario.rol
    )

    stmt = (
        select(Almacen)
        .where(
            Almacen.activo.is_(True),
            Almacen.codigo.in_(codigos),
        )
        .order_by(
            Almacen.codigo
        )
    )

    almacenes = (
        db.scalars(stmt)
        .all()
    )

    return [
        CompraAlmacenCatalogoItem(
            id=item.id,
            codigo=item.codigo,
            nombre=item.nombre,
        )
        for item in almacenes
    ]


@router.get(
    "/catalogos/proveedores",
    response_model=list[
        CompraProveedorCatalogoItem
    ],
)
def listar_proveedores_compra(
    buscar: str | None = Query(
        default=None,
        max_length=100,
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
            "HSE",
        )
    ),
):
    stmt = (
        select(Proveedor)
        .where(
            Proveedor.estado.ilike(
                "ACTIVO"
            )
        )
    )

    if buscar:
        buscar = buscar.strip()

        if buscar:
            stmt = stmt.where(
                Proveedor.razon_social.ilike(
                    f"%{buscar}%"
                )
            )

    stmt = stmt.order_by(
        Proveedor.razon_social
    )

    proveedores = (
        db.scalars(stmt)
        .all()
    )

    return [
        CompraProveedorCatalogoItem(
            id=item.id,
            razon_social=(
                item.razon_social
            ),
        )
        for item in proveedores
    ]


@router.get(
    "/catalogos/productos",
    response_model=list[
        CompraProductoCatalogoItem
    ],
)
def listar_productos_compra(
    buscar: str | None = Query(
        default=None,
        max_length=100,
    ),
    limite: int = Query(
        default=50,
        ge=1,
        le=100,
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
            "HSE",
        )
    ),
):
    stmt = (
        select(Producto)
        .where(
            Producto.activo.is_(True)
        )
    )

    if buscar:
        buscar = buscar.strip()

        if buscar:
            patron = f"%{buscar}%"

            stmt = stmt.where(
                or_(
                    Producto.codigo.ilike(
                        patron
                    ),
                    Producto.descripcion.ilike(
                        patron
                    ),
                    Producto.marca.ilike(
                        patron
                    ),
                )
            )

    stmt = (
        stmt
        .order_by(
            Producto.codigo
        )
        .limit(limite)
    )

    productos = (
        db.scalars(stmt)
        .all()
    )

    return [
        CompraProductoCatalogoItem(
            id=item.id,
            codigo=item.codigo,
            descripcion=item.descripcion,
            marca=item.marca,
            unidad=item.unidad,
        )
        for item in productos
    ]


@router.post(
    "/simular",
    response_model=CompraRespuesta,
)
def simular_compra(
    datos: CompraCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
            "HSE",
        )
    ),
):
    try:
        respuesta = registrar_compra(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
            usuario_rol=usuario.rol,
        )

        db.rollback()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


@router.post(
    "",
    response_model=CompraRespuesta,
    status_code=201,
)
def crear_compra(
    datos: CompraCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
            "HSE",
        )
    ),
):
    try:
        respuesta = registrar_compra(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
            usuario_rol=usuario.rol,
        )

        db.commit()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise
