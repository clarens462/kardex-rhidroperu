from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.schemas.ajuste import (
    AjustePositivoCrear,
    AjustePositivoRespuesta,
    AjusteNegativoCrear,
    AjusteNegativoRespuesta,
)
from app.services.ajuste import (
    registrar_ajuste_positivo,
    registrar_ajuste_negativo,
)



router = APIRouter(
    prefix="/api/ajustes",
    tags=["Ajustes"],
)


@router.post(
    "/positivos/simular",
    response_model=AjustePositivoRespuesta,
)
def simular_ajuste_positivo(
    datos: AjustePositivoCrear,
    db: Session = Depends(get_db),
):
    """
    Simula un ajuste positivo.

    Ejecuta temporalmente:
    - movimiento AJUSTE_POSITIVO
    - detalle
    - valorizacion
    - nuevo lote
    - aumento de stock

    Al final realiza ROLLBACK.
    """

    try:
        respuesta = registrar_ajuste_positivo(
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
    "/positivos",
    response_model=AjustePositivoRespuesta,
    status_code=201,
)
def crear_ajuste_positivo(
    datos: AjustePositivoCrear,
    db: Session = Depends(get_db),
):
    """
    Registra un ajuste positivo real.

    Ejecuta en una sola transaccion:
    - movimiento AJUSTE_POSITIVO
    - detalle
    - valorizacion al mayor costo historico
    - nuevo lote
    - aumento de stock

    Si algo falla:
    ROLLBACK completo.
    """

    try:
        respuesta = registrar_ajuste_positivo(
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

@router.post(
    "/negativos/simular",
    response_model=AjusteNegativoRespuesta,
)
def simular_ajuste_negativo(
    datos: AjusteNegativoCrear,
    db: Session = Depends(get_db),
):
    """
    Simula un ajuste negativo mediante FIFO.

    Ejecuta temporalmente:
    - movimiento AJUSTE_NEGATIVO
    - detalle
    - consumos FIFO
    - descuento de lotes
    - descuento de stock

    Al final hace ROLLBACK.
    """

    try:
        respuesta = registrar_ajuste_negativo(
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
    "/negativos",
    response_model=AjusteNegativoRespuesta,
    status_code=201,
)
def crear_ajuste_negativo(
    datos: AjusteNegativoCrear,
    db: Session = Depends(get_db),
):
    """
    Registra un ajuste negativo real usando FIFO.

    Ejecuta en una sola transaccion:
    - movimiento AJUSTE_NEGATIVO
    - detalle
    - consumos FIFO
    - descuento de lotes
    - descuento de stock

    Si cualquier paso falla:
    ROLLBACK completo.
    """

    try:
        respuesta = registrar_ajuste_negativo(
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