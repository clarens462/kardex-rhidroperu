from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
)

from app.core.file_response import VerifiedFileResponse

from sqlalchemy.orm import Session

from app.core.dependencies import (
    requerir_permiso,
    requerir_roles,
)

from app.database.connection import (
    get_db,
)

from app.models.usuario import Usuario

from app.schemas.maar_evidencia import (
    MAAREvidenciaRespuesta,
    MAAREvidenciasListadoRespuesta,
)

from app.services.maar_evidencia import (
    guardar_evidencia_maar,
    listar_evidencias_maar,
    obtener_archivo_evidencia_maar,
)


router = APIRouter(
    prefix="/api/hse/maar",
    tags=["HSE - MAAR Evidencias"],
)


# =========================================================
# SUBIR EVIDENCIA
# =========================================================


@router.post(
    "/{maar_id}/evidencias",
    response_model=(
        MAAREvidenciaRespuesta
    ),
    status_code=201,
)
async def subir_evidencia_maar(
    maar_id: int,

    tipo_evidencia: str = Form(
        ...
    ),

    seguimiento_id: int | None = Form(
        default=None
    ),

    archivo: UploadFile = File(
        ...
    ),

    db: Session = Depends(
        get_db
    ),

    usuario: Usuario = Depends(
        requerir_permiso("maar.evidencias.crear")
    ),
):

    ruta_guardada: Path | None = None

    try:

        (
            respuesta,
            ruta_guardada,
        ) = await guardar_evidencia_maar(
            db=db,

            maar_id=maar_id,

            tipo_evidencia=(
                tipo_evidencia
            ),

            seguimiento_id=(
                seguimiento_id
            ),

            archivo=archivo,

            usuario_id=(
                usuario.id
            ),

            usuario_rol=(
                usuario.rol
            ),
        )

        db.commit()

        return respuesta

    except HTTPException:

        db.rollback()

        if (
            ruta_guardada is not None
            and ruta_guardada.exists()
        ):
            ruta_guardada.unlink(
                missing_ok=True
            )

        raise

    except Exception:

        db.rollback()

        if (
            ruta_guardada is not None
            and ruta_guardada.exists()
        ):
            ruta_guardada.unlink(
                missing_ok=True
            )

        raise


# =========================================================
# LISTAR
# =========================================================


@router.get(
    "/{maar_id}/evidencias",
    response_model=(
        MAAREvidenciasListadoRespuesta
    ),
)
def consultar_evidencias_maar(
    maar_id: int,

    db: Session = Depends(
        get_db
    ),

    usuario: Usuario = Depends(
        requerir_permiso(
            "maar.evidencias.ver",
        )
    ),
):

    return listar_evidencias_maar(
        db=db,

        maar_id=maar_id,

        usuario_rol=(
            usuario.rol
        ),
    )


# =========================================================
# VISUALIZAR / DESCARGAR
# =========================================================


@router.get(
    "/{maar_id}/evidencias/"
    "{evidencia_id}/archivo",
)
def obtener_archivo_evidencia(
    maar_id: int,
    evidencia_id: int,

    descargar: bool = Query(
        default=False
    ),

    db: Session = Depends(
        get_db
    ),

    usuario: Usuario = Depends(
        requerir_permiso(
            "maar.evidencias.archivo.ver",
        )
    ),
):

    evidencia, ruta = (
        obtener_archivo_evidencia_maar(
            db=db,

            maar_id=maar_id,

            evidencia_id=(
                evidencia_id
            ),

            usuario_rol=(
                usuario.rol
            ),
        )
    )

    return VerifiedFileResponse(
        path=str(ruta),
        expected_sha256=evidencia.sha256,
        expected_size=evidencia.tamano_bytes,

        media_type=(
            evidencia.mime_type
        ),

        filename=(
            evidencia.nombre_original
        ),

        content_disposition_type=(
            "attachment"
            if descargar
            else "inline"
        ),

        headers={
            "X-Content-Type-Options": (
                "nosniff"
            ),

            "Cache-Control": (
                "private, no-store"
            ),
        },
    )
