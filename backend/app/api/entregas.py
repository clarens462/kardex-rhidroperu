from fastapi import (
    Response,
    APIRouter,
    Depends,
    HTTPException,
)
from sqlalchemy.orm import Session

from sqlalchemy.exc import IntegrityError

from app.services import salida_entrega
from app.core.dependencies import requerir_roles
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.inventario_fisico import (
    OperacionPendienteInventarioRespuesta,
)
from app.schemas.entrega import (
    EntregaAnular,
    EntregaAnulacionRespuesta,
    EntregaCrear,
    EntregaRespuesta,
)
from app.services.cola_inventario import (
    intentar_encolar_entrega,
)
from app.services.entrega import (
    anular_entrega,
    registrar_entrega,
)
from app.core.dependencies import requerir_permiso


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
        requerir_permiso('movimientos.entregas.simular')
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
    response_model=(
        EntregaRespuesta
        | OperacionPendienteInventarioRespuesta
    ),
    status_code=201,
)
def crear_entrega(
    datos: EntregaCrear,
    response: Response,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('movimientos.entregas.crear')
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
        if datos.numero_documento is None:
            resultado = salida_entrega.registrar_salida(db, datos, usuario)
            db.commit()
            if getattr(resultado, 'repetida', False):
                response.status_code = 200
            return resultado

        if not salida_entrega.legado_permitido():
            raise HTTPException(status_code=422, detail='Las entregas ya no llevan guía interna.')

        pendiente = intentar_encolar_entrega(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
        )

        if pendiente is not None:
            db.commit()
            return pendiente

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

    except IntegrityError as error:
        db.rollback()
        if datos.clave_idempotencia and 'uq_entrega_operaciones_clave' in str(error):
            response.status_code = 200
            return salida_entrega.repetir_tras_conflicto(db, datos, usuario)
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
        requerir_permiso('movimientos.anular')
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
