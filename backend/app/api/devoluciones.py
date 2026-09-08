from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.schemas.devolucion import (
    DevolucionCrear,
    DevolucionRespuesta,
)
from app.services.devolucion import registrar_devolucion


router = APIRouter(
    prefix="/api/devoluciones",
    tags=["Devoluciones"],
)


@router.post(
    "/simular",
    response_model=DevolucionRespuesta,
)
def simular_devolucion(
    datos: DevolucionCrear,
    db: Session = Depends(get_db),
):
    """
    Simula una devolucion completa.

    Ejecuta temporalmente:
    - movimiento DEVOLUCION
    - detalles
    - valorizacion al mayor costo historico
    - creacion de lotes DEVOLUCION
    - aumento de stock

    Al final hace ROLLBACK.
    """

    try:
        respuesta = registrar_devolucion(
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
    response_model=DevolucionRespuesta,
    status_code=201,
)
def crear_devolucion(
    datos: DevolucionCrear,
    db: Session = Depends(get_db),
):
    """
    Registra una devolucion real.

    La operacion completa se ejecuta dentro
    de una sola transaccion:

    - movimiento DEVOLUCION
    - detalles
    - valorizacion al mayor costo historico
    - creacion de lotes DEVOLUCION
    - aumento de stock

    Si cualquier paso falla:
    ROLLBACK completo.
    """

    try:
        respuesta = registrar_devolucion(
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