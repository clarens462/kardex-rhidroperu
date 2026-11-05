from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)

from sqlalchemy.orm import Session

from app.core.dependencies import (
    requerir_permiso,
    requerir_roles,
)
from app.database.connection import get_db
from app.models.usuario import Usuario

from app.schemas.maestros_epp import (
    ProductoEPPActualizar,
    ProductoEPPCrear,
    ProductoEPPRespuesta,
    TipoEPPActualizar,
    TipoEPPCrear,
    TipoEPPRespuesta,
)

from app.services.maestros_epp import (
    actualizar_producto_epp,
    actualizar_tipo_epp,
    crear_producto_epp,
    crear_tipo_epp,
    listar_productos_epp,
    listar_tipos_epp,
)


router = APIRouter(
    prefix="/api/epp",
    tags=["EPP - Maestros"],
)


# =========================================================
# TIPOS EPP
# =========================================================


@router.get(
    "/tipos",
    response_model=list[TipoEPPRespuesta],
)
def consultar_tipos_epp(
    solo_activos: bool = Query(
        default=True
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('tipos.ver')
    ),
):
    return listar_tipos_epp(
        db=db,
        solo_activos=solo_activos,
    )


@router.post(
    "/tipos",
    response_model=TipoEPPRespuesta,
    status_code=201,
)
def registrar_tipo_epp(
    datos: TipoEPPCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("tipos.crear")
    ),
):
    try:
        respuesta = crear_tipo_epp(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
        )

        db.commit()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


@router.patch(
    "/tipos/{tipo_epp_id}",
    response_model=TipoEPPRespuesta,
)
def modificar_tipo_epp(
    tipo_epp_id: int,
    datos: TipoEPPActualizar,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("tipos.editar")
    ),
):
    try:
        respuesta = actualizar_tipo_epp(
            db=db,
            tipo_epp_id=tipo_epp_id,
            datos=datos,
            usuario_id=usuario.id,
        )

        db.commit()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


# =========================================================
# PRODUCTOS EPP
# =========================================================


@router.get(
    "/productos",
    response_model=list[
        ProductoEPPRespuesta
    ],
)
def consultar_productos_epp(
    tipo_epp_id: int | None = Query(
        default=None,
        ge=1,
    ),
    solo_activos: bool = Query(
        default=True
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('productos.ver')
    ),
):
    return listar_productos_epp(
        db=db,
        tipo_epp_id=tipo_epp_id,
        solo_activos=solo_activos,
    )


@router.post(
    "/productos",
    response_model=ProductoEPPRespuesta,
    status_code=201,
)
def registrar_producto_epp(
    datos: ProductoEPPCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("productos.crear")
    ),
):
    try:
        respuesta = crear_producto_epp(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
        )

        db.commit()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


@router.patch(
    "/productos/{producto_epp_id}",
    response_model=ProductoEPPRespuesta,
)
def modificar_producto_epp(
    producto_epp_id: int,
    datos: ProductoEPPActualizar,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("productos.editar")
    ),
):
    try:
        respuesta = actualizar_producto_epp(
            db=db,
            producto_epp_id=(
                producto_epp_id
            ),
            datos=datos,
            usuario_id=usuario.id,
        )

        db.commit()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise