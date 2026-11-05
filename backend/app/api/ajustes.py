from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_roles, requerir_permiso
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.ajuste import (
    AjusteNegativoCrear,
    AjusteNegativoRespuesta,
    AjustePositivoCrear,
    AjustePositivoRespuesta,
)
from app.services.ajuste import (
    registrar_ajuste_negativo,
    registrar_ajuste_positivo,
)


router = APIRouter(
    prefix="/api/ajustes",
    tags=["Ajustes"],
)


# =========================================================
# SIMULAR AJUSTE POSITIVO
# =========================================================


@router.post(
    "/positivos/simular",
    response_model=AjustePositivoRespuesta,
)
def simular_ajuste_positivo(
    datos: AjustePositivoCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("positivos.simular")
    ),
):
    """
    Simula un ajuste positivo.

    Requiere usuario autenticado con rol:
    - ADMIN
    - ALMACEN

    Ejecuta temporalmente:
    - movimiento AJUSTE_POSITIVO
    - detalles
    - valorizacion al mayor costo historico
    - creacion de lote
    - aumento de stock
    - usuario responsable

    Al finalizar realiza ROLLBACK.
    """

    try:
        respuesta = registrar_ajuste_positivo(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
        simular=True,
        )

        db.rollback()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


# =========================================================
# REGISTRAR AJUSTE POSITIVO REAL
# =========================================================


@router.post(
    "/positivos",
    response_model=AjustePositivoRespuesta,
    status_code=201,
)
def crear_ajuste_positivo(
    datos: AjustePositivoCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("positivos.crear")
    ),
):
    """
    Registra un ajuste positivo real.

    Requiere usuario autenticado con rol:
    - ADMIN
    - ALMACEN

    Ejecuta en una sola transaccion:
    - movimiento AJUSTE_POSITIVO
    - detalles
    - valorizacion al mayor costo historico
    - creacion de lote
    - aumento de stock
    - usuario responsable

    Si ocurre cualquier error:
    ROLLBACK completo.
    """

    try:
        respuesta = registrar_ajuste_positivo(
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


# =========================================================
# SIMULAR AJUSTE NEGATIVO
# =========================================================


@router.post(
    "/negativos/simular",
    response_model=AjusteNegativoRespuesta,
)
def simular_ajuste_negativo(
    datos: AjusteNegativoCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("negativos.simular")
    ),
):
    """
    Simula un ajuste negativo mediante FIFO.

    Requiere usuario autenticado con rol:
    - ADMIN
    - ALMACEN

    Ejecuta temporalmente:
    - movimiento AJUSTE_NEGATIVO
    - detalles
    - consumos FIFO
    - descuento de lotes
    - descuento de stock
    - usuario responsable

    Al finalizar realiza ROLLBACK.
    """

    try:
        respuesta = registrar_ajuste_negativo(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
        simular=True,
        )

        db.rollback()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


# =========================================================
# REGISTRAR AJUSTE NEGATIVO REAL
# =========================================================


@router.post(
    "/negativos",
    response_model=AjusteNegativoRespuesta,
    status_code=201,
)
def crear_ajuste_negativo(
    datos: AjusteNegativoCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("negativos.crear")
    ),
):
    """
    Registra un ajuste negativo real mediante FIFO.

    Requiere usuario autenticado con rol:
    - ADMIN
    - ALMACEN

    Ejecuta en una sola transaccion:
    - movimiento AJUSTE_NEGATIVO
    - detalles
    - consumos FIFO
    - descuento de lotes
    - descuento de stock
    - usuario responsable

    Si ocurre cualquier error:
    ROLLBACK completo.
    """

    try:
        respuesta = registrar_ajuste_negativo(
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