from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_roles
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.entrega import (
    EntregaAnular,
    EntregaAnulacionRespuesta,
    EntregaCrear,
    EntregaRespuesta,
)
from app.services.entrega import (
    anular_entrega,
    registrar_entrega,
)


router = APIRouter(
    prefix="/api/entregas",
    tags=["Entregas"],
)


# =========================================================
# SIMULAR ENTREGA
# =========================================================


@router.post(
    "/simular",
    response_model=EntregaRespuesta,
)
def simular_entrega(
    datos: EntregaCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
        )
    ),
):
    """
    Simula una entrega utilizando FIFO.

    Requiere usuario autenticado con rol:
    - ADMIN
    - ALMACEN

    Ejecuta temporalmente:
    - movimiento ENTREGA
    - detalles
    - consumos FIFO
    - descuento de lotes
    - descuento de stock

    Al finalizar realiza ROLLBACK.
    """

    try:
        respuesta = registrar_entrega(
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


# =========================================================
# REGISTRAR ENTREGA REAL
# =========================================================


@router.post(
    "",
    response_model=EntregaRespuesta,
    status_code=201,
)
def crear_entrega(
    datos: EntregaCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
        )
    ),
):
    """
    Registra una entrega real utilizando FIFO.

    Requiere usuario autenticado con rol:
    - ADMIN
    - ALMACEN

    Ejecuta en una sola transaccion:
    - movimiento ENTREGA
    - detalles
    - consumos FIFO
    - descuento de lotes
    - descuento de stock
    - usuario responsable

    Si ocurre cualquier error:
    ROLLBACK completo.
    """

    try:
        respuesta = registrar_entrega(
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
# ANULAR ENTREGA
# =========================================================


@router.post(
    "/{movimiento_id}/anular",
    response_model=EntregaAnulacionRespuesta,
)
def anular_entrega_registrada(
    movimiento_id: int,
    datos: EntregaAnular,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
        )
    ),
):
    """
    Anula una entrega confirmada.

    La entrega NO se elimina.

    Se restauran:
    - lotes FIFO originales
    - stock del almacen

    Se conserva toda la trazabilidad
    y el movimiento queda ANULADO.
    """

    try:
        respuesta = anular_entrega(
            db=db,
            movimiento_id=movimiento_id,
            motivo=datos.motivo,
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
