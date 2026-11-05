from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)

from sqlalchemy.orm import Session

from app.core.dependencies import (
    requerir_permiso,
    requerir_roles,
)

from app.database.connection import get_db

from app.models.usuario import Usuario

from app.schemas.reposicion_hse import (
    EstadoReposicionHSERespuesta,
    ReposicionHSECrear,
    ReposicionHSERespuesta,
)

from app.services.reposicion_hse import (
    obtener_estado_reposicion_hse,
    registrar_reposicion_hse,
)
from app.schemas.inventario_fisico import OperacionPendienteInventarioRespuesta
from app.services.cola_inventario import intentar_encolar_reposicion_hse


router = APIRouter(
    prefix="/api/hse/reposiciones",
    tags=["HSE - Reposiciones"],
)


# =========================================================
# REGISTRAR REPOSICION
# =========================================================


@router.post(
    "",
    response_model=(
        ReposicionHSERespuesta
        | OperacionPendienteInventarioRespuesta
    ),
    status_code=201,
)
def crear_reposicion_hse(
    datos: ReposicionHSECrear,

    db: Session = Depends(get_db),

    usuario: Usuario = Depends(
        requerir_permiso('reposiciones.crear')
    ),
):
    try:
        pendiente = (
            intentar_encolar_reposicion_hse(
                db=db,
                datos=datos,
                usuario_id=usuario.id,
                usuario_rol=usuario.rol,
            )
        )

        if pendiente is not None:
            db.commit()
            return pendiente

        respuesta = registrar_reposicion_hse(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
            usuario_rol=usuario.rol,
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
# CONSULTAR SALDO DE UNA NECESIDAD
# =========================================================


@router.get(
    "/detalles/{inspeccion_detalle_id}",
    response_model=EstadoReposicionHSERespuesta,
)
def consultar_estado_reposicion(
    inspeccion_detalle_id: int,

    db: Session = Depends(get_db),

    usuario: Usuario = Depends(
        requerir_permiso(
            "detalles.ver",
        )
    ),
):
    return obtener_estado_reposicion_hse(
        db=db,
        inspeccion_detalle_id=(
            inspeccion_detalle_id
        ),
    )
