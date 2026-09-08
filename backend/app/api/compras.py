from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.schemas.compra import (
    CompraCrear,
    CompraRespuesta,
)
from app.services.compra import registrar_compra

from app.core.dependencies import requerir_roles
from app.models.usuario import Usuario


router = APIRouter(
    prefix="/api/compras",
    tags=["Compras"],
)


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
        )
    ),
):
    try:
        respuesta = registrar_compra(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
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
        )
    ),
):
    try:
        respuesta = registrar_compra(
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