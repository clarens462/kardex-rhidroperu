from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.schemas.entrega import (
    EntregaCrear,
    EntregaRespuesta,
)
from app.services.entrega import registrar_entrega


router = APIRouter(
    prefix="/api/entregas",
    tags=["Entregas"],
)


@router.post(
    "/simular",
    response_model=EntregaRespuesta,
)
def simular_entrega(
    datos: EntregaCrear,
    db: Session = Depends(get_db),
):
    """
    Simula una entrega FIFO completa.

    Crea temporalmente:
    - movimiento
    - detalles
    - consumos FIFO
    - descuento de lotes
    - descuento de stock

    Al final hace ROLLBACK.
    """

    try:
        respuesta = registrar_entrega(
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
    response_model=EntregaRespuesta,
    status_code=201,
)
def crear_entrega(
    datos: EntregaCrear,
    db: Session = Depends(get_db),
):
    """
    Registra una entrega FIFO real.

    Toda la operacion se ejecuta dentro de
    una sola transaccion:

    - movimiento ENTREGA
    - detalles
    - consumos FIFO
    - descuento de lotes
    - descuento de stock

    Si cualquier paso falla:
    ROLLBACK completo.
    """

    try:
        respuesta = registrar_entrega(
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