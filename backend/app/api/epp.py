from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)

from sqlalchemy.orm import Session

from app.core.dependencies import requerir_roles
from app.database.connection import get_db

from app.models.usuario import Usuario

from app.schemas.entrega_epp import (
    EntregaEPPCrear,
    EntregaEPPRespuesta,
)

from app.schemas.historial_epp import (
    HistorialEPPTrabajadorRespuesta,
)

from app.services.entrega_epp import (
    registrar_entrega_epp,
)

from app.services.historial_epp import (
    listar_historial_epp_trabajador,
)


router = APIRouter(
    prefix="/api/epp",
    tags=["EPP"],
)


# =========================================================
# REGISTRAR ENTREGA EPP
# =========================================================

@router.post(
    "/entregas",
    response_model=EntregaEPPRespuesta,
    status_code=201,
)
def crear_entrega_epp(
    datos: EntregaEPPCrear,

    db: Session = Depends(get_db),

    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "HSE",
        )
    ),
):
    try:
        respuesta = registrar_entrega_epp(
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
# HISTORIAL EPP DE TRABAJADOR
# =========================================================

@router.get(
    "/trabajadores/{trabajador_id}/historial",
    response_model=(
        HistorialEPPTrabajadorRespuesta
    ),
)
def obtener_historial_epp(
    trabajador_id: int,

    db: Session = Depends(get_db),

    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "HSE",
        )
    ),
):
    return listar_historial_epp_trabajador(
        db=db,
        trabajador_id=trabajador_id,
        usuario_rol=usuario.rol,
    )