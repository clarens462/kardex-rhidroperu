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

from app.schemas.inspeccion_hse import (
    HistorialInspeccionesActivoHSE,
    InspeccionHSECrear,
    InspeccionHSERespuesta,
)

from app.services.inspeccion_hse import (
    listar_inspecciones_activo_hse,
    obtener_inspeccion_hse,
    registrar_inspeccion_hse,
)


router = APIRouter(
    prefix="/api/hse",
    tags=["HSE - Inspecciones"],
)


# =========================================================
# REGISTRAR INSPECCION
# =========================================================


@router.post(
    "/inspecciones",
    response_model=InspeccionHSERespuesta,
    status_code=201,
)
def crear_inspeccion(
    datos: InspeccionHSECrear,

    db: Session = Depends(get_db),

    usuario: Usuario = Depends(
        requerir_permiso("inspecciones.crear")
    ),
):
    try:
        respuesta = registrar_inspeccion_hse(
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
# OBTENER INSPECCION
# =========================================================


@router.get(
    "/inspecciones/{inspeccion_id}",
    response_model=InspeccionHSERespuesta,
)
def consultar_inspeccion(
    inspeccion_id: int,

    db: Session = Depends(get_db),

    usuario: Usuario = Depends(
        requerir_permiso(
            "inspecciones.ver",
        )
    ),
):
    return obtener_inspeccion_hse(
        db=db,
        inspeccion_id=inspeccion_id,
    )


# =========================================================
# HISTORIAL DEL ACTIVO
# =========================================================


@router.get(
    "/activos/{activo_id}/inspecciones",
    response_model=(
        HistorialInspeccionesActivoHSE
    ),
)
def consultar_inspecciones_activo(
    activo_id: int,

    db: Session = Depends(get_db),

    usuario: Usuario = Depends(
        requerir_permiso(
            "activos.inspecciones.ver",
        )
    ),
):
    return listar_inspecciones_activo_hse(
        db=db,
        activo_id=activo_id,
    )