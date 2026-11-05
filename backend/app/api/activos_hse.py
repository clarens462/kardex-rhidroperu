from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)

from sqlalchemy.orm import Session

from app.core.dependencies import (
    requerir_permiso,
    requerir_roles,
)

from app.database.connection import get_db
from app.models.usuario import Usuario

from app.schemas.activo_hse import (
    ActivoHSEActualizar,
    ActivoHSEAsignar,
    ActivoHSECerrarAsignacion,
    ActivoHSECrear,
    ActivoHSEHistorialRespuesta,
    ActivoHSERespuesta,
)

from app.services.activo_hse import (
    actualizar_activo_hse,
    asignar_activo_hse,
    cerrar_asignacion_activo_hse,
    crear_activo_hse,
    listar_activos_hse,
    obtener_activo_hse,
    obtener_historial_activo_hse,
)


router = APIRouter(
    prefix="/api/hse/activos",
    tags=["HSE - Activos"],
)


# =========================================================
# LISTAR
# =========================================================


@router.get(
    "",
    response_model=list[
        ActivoHSERespuesta
    ],
)
def consultar_activos_hse(
    tipo: str | None = Query(
        default=None
    ),
    estado: str | None = Query(
        default=None
    ),
    solo_activos: bool = Query(
        default=True
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "activos.ver",
        )
    ),
):
    return listar_activos_hse(
        db=db,
        tipo=tipo,
        estado=estado,
        solo_activos=solo_activos,
    )


# =========================================================
# CREAR
# =========================================================


@router.post(
    "",
    response_model=ActivoHSERespuesta,
    status_code=201,
)
def registrar_activo_hse(
    datos: ActivoHSECrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('activos.crear')
    ),
):
    try:
        respuesta = crear_activo_hse(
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
# OBTENER
# =========================================================


@router.get(
    "/{activo_id}",
    response_model=ActivoHSERespuesta,
)
def consultar_activo_hse(
    activo_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "activos.ver",
        )
    ),
):
    return obtener_activo_hse(
        db=db,
        activo_id=activo_id,
    )


# =========================================================
# ACTUALIZAR
# =========================================================


@router.patch(
    "/{activo_id}",
    response_model=ActivoHSERespuesta,
)
def modificar_activo_hse(
    activo_id: int,
    datos: ActivoHSEActualizar,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("activos.editar")
    ),
):
    try:
        respuesta = actualizar_activo_hse(
            db=db,
            activo_id=activo_id,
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
# ASIGNAR / TRASLADAR
# =========================================================


@router.post(
    "/{activo_id}/asignaciones",
    response_model=ActivoHSERespuesta,
    status_code=201,
)
def asignar_o_trasladar_activo(
    activo_id: int,
    datos: ActivoHSEAsignar,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('activos.asignaciones.crear')
    ),
):
    try:
        respuesta = asignar_activo_hse(
            db=db,
            activo_id=activo_id,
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
# CERRAR ASIGNACION
# =========================================================


@router.post(
    "/{activo_id}/cerrar-asignacion",
    response_model=ActivoHSERespuesta,
)
def cerrar_asignacion(
    activo_id: int,
    datos: ActivoHSECerrarAsignacion,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('activos.cerrar_asignacion')
    ),
):
    try:
        respuesta = (
            cerrar_asignacion_activo_hse(
                db=db,
                activo_id=activo_id,
                datos=datos,
                usuario_id=usuario.id,
            )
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
# HISTORIAL
# =========================================================


@router.get(
    "/{activo_id}/historial",
    response_model=(
        ActivoHSEHistorialRespuesta
    ),
)
def consultar_historial_activo(
    activo_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "activos.historial.ver",
        )
    ),
):
    return obtener_historial_activo_hse(
        db=db,
        activo_id=activo_id,
    )