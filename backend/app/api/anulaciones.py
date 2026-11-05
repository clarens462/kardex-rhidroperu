from fastapi import APIRouter, Depends, HTTPException

from app.models.usuario import Usuario
from app.core.dependencies import requerir_roles
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.services.anulacion_movimiento import (
    anular_movimiento,
    AnulacionMovimientoError,
)
from app.core.dependencies import requerir_permiso


router = APIRouter(
    prefix="/api/anulaciones",
    tags=["Anulaciones"],
)


@router.post("/movimiento/{movimiento_id}")
def anular_movimiento_api(
    movimiento_id: int,
    motivo: str,
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(
        requerir_permiso('movimientos.anular')
    ),
):

    try:

        movimiento = anular_movimiento(
            db=db,
            movimiento_id=movimiento_id,
            usuario_id=usuario_actual.id,
            motivo=motivo,
        )


        return {
            "estado": "ok",
            "mensaje": "Movimiento anulado correctamente",
            "movimiento_id": movimiento.id,
            "tipo": movimiento.tipo,
            "nuevo_estado": movimiento.estado,
        }


    except HTTPException:
        db.rollback()
        raise

    except AnulacionMovimientoError as error:

        db.rollback()

        raise HTTPException(
            status_code=400,
            detail=str(error),
        )


    except Exception as error:

        db.rollback()

        raise HTTPException(
            status_code=500,
            detail=str(error),
        )
