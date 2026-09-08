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
):
    """
    Simula una compra completa.

    Ejecuta movimiento, detalles, lotes y stock,
    pero al final hace ROLLBACK.

    No modifica permanentemente el Kardex.
    """

    try:
        respuesta = registrar_compra(
            db=db,
            datos=datos,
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
):
    """
    Registra una compra real.

    La operacion completa se ejecuta dentro de
    una sola transaccion:

    - movimiento
    - detalles
    - lotes
    - actualizacion de stock

    Si algo falla, se hace rollback completo.
    """

    try:
        respuesta = registrar_compra(
            db=db,
            datos=datos,
        )

        db.commit()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise