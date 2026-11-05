from datetime import date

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

from app.schemas.maar import (
    MAARAnular,
    MAARCerrar,
    MAARCrear,
    MAARHistorialRespuesta,
    MAARRespuesta,
    MAARSeguimientoCrear,
    MAARSeguimientoRespuesta,
)

from app.services.maar import (
    agregar_seguimiento_maar,
    anular_maar,
    cerrar_maar,
    crear_maar,
    listar_maars,
    obtener_historial_maar,
    obtener_maar,
)


router = APIRouter(
    prefix="/api/hse/maar",
    tags=["HSE - MAAR"],
)


# =========================================================
# LISTAR
# =========================================================


@router.get(
    "",
    response_model=list[
        MAARRespuesta
    ],
)
def consultar_maars(
    proyecto_id: int | None = Query(
        default=None,
        ge=1,
    ),
    estado: str | None = Query(
        default=None,
    ),
    tipo_hallazgo: str | None = Query(
        default=None,
    ),
    nivel_riesgo: str | None = Query(
        default=None,
    ),
    trabajador_observado_id: (
        int | None
    ) = Query(
        default=None,
        ge=1,
    ),
    fecha_desde: date | None = Query(
        default=None,
    ),
    fecha_hasta: date | None = Query(
        default=None,
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "maar.ver"
        )
    ),
):
    return listar_maars(
        db=db,
        proyecto_id=proyecto_id,
        estado=estado,
        tipo_hallazgo=tipo_hallazgo,
        nivel_riesgo=nivel_riesgo,
        trabajador_observado_id=(
            trabajador_observado_id
        ),
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
    )


# =========================================================
# CREAR
# =========================================================


@router.post(
    "",
    response_model=MAARRespuesta,
    status_code=201,
)
def registrar_maar(
    datos: MAARCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('maar.crear')
    ),
):
    try:
        respuesta = crear_maar(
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
    "/{maar_id}",
    response_model=MAARRespuesta,
)
def consultar_maar(
    maar_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "maar.ver",
        )
    ),
):
    return obtener_maar(
        db=db,
        maar_id=maar_id,
    )


# =========================================================
# AGREGAR SEGUIMIENTO
# =========================================================


@router.post(
    "/{maar_id}/seguimientos",
    response_model=(
        MAARSeguimientoRespuesta
    ),
    status_code=201,
)
def registrar_seguimiento(
    maar_id: int,
    datos: MAARSeguimientoCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("maar.seguimientos.crear")
    ),
):
    try:
        respuesta = (
            agregar_seguimiento_maar(
                db=db,
                maar_id=maar_id,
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
# HISTORIAL / SEGUIMIENTOS
# =========================================================


@router.get(
    "/{maar_id}/seguimientos",
    response_model=(
        MAARHistorialRespuesta
    ),
)
def consultar_seguimientos(
    maar_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "maar.seguimientos.ver",
        )
    ),
):
    return obtener_historial_maar(
        db=db,
        maar_id=maar_id,
    )


# =========================================================
# CERRAR
# =========================================================


@router.post(
    "/{maar_id}/cerrar",
    response_model=(
        MAARHistorialRespuesta
    ),
)
def cerrar_reporte_maar(
    maar_id: int,
    datos: MAARCerrar,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("maar.cerrar")
    ),
):
    try:
        respuesta = cerrar_maar(
            db=db,
            maar_id=maar_id,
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
# ANULAR
# =========================================================


@router.post(
    "/{maar_id}/anular",
    response_model=MAARRespuesta,
)
def anular_reporte_maar(
    maar_id: int,
    datos: MAARAnular,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("maar.anular")
    ),
):
    try:
        respuesta = anular_maar(
            db=db,
            maar_id=maar_id,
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