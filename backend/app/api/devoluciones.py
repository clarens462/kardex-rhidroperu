from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_roles
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.inventario_fisico import (
    OperacionPendienteInventarioRespuesta,
)
from app.schemas.devolucion import (
    DevolucionCrear,
    DevolucionRespuesta,
)
from app.services.cola_inventario import (
    intentar_encolar_devolucion,
)
from app.services.devolucion import (
    registrar_devolucion,
)
from app.core.dependencies import requerir_permiso


router = APIRouter(
    prefix="/api/devoluciones",
    tags=["Devoluciones"],
)


# =========================================================
# SIMULAR DEVOLUCION
# =========================================================


@router.post(
    "/simular",
    response_model=DevolucionRespuesta,
)
def simular_devolucion(
    datos: DevolucionCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('devoluciones.simular')
    ),
):
    """
    Simula una devolucion.

    Requiere usuario autenticado con rol:
    - ADMIN
    - ALMACEN

    Ejecuta temporalmente:
    - movimiento DEVOLUCION
    - detalles
    - valorizacion al mayor costo historico
    - creacion de lote DEVOLUCION
    - aumento de stock
    - usuario responsable

    Al finalizar realiza ROLLBACK.
    """

    try:
        respuesta = registrar_devolucion(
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
# REGISTRAR DEVOLUCION REAL
# =========================================================


@router.post(
    "",
    response_model=(
        DevolucionRespuesta
        | OperacionPendienteInventarioRespuesta
    ),
    status_code=201,
)
def crear_devolucion(
    datos: DevolucionCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('devoluciones.crear')
    ),
):
    """
    Registra una devolucion real.

    Requiere usuario autenticado con rol:
    - ADMIN
    - ALMACEN

    Ejecuta en una sola transaccion:
    - movimiento DEVOLUCION
    - detalles
    - valorizacion al mayor costo historico
    - creacion de lote DEVOLUCION
    - aumento de stock
    - usuario responsable

    Si ocurre cualquier error:
    ROLLBACK completo.
    """

    try:
        pendiente = intentar_encolar_devolucion(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
        )

        if pendiente is not None:
            db.commit()
            return pendiente

        respuesta = registrar_devolucion(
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