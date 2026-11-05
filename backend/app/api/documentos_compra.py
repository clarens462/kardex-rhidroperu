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

from app.core.dependencies import requerir_roles, requerir_permiso
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.documento_compra import (
    DocumentoCompraRespuesta,
    DocumentosCompraListadoRespuesta,
)
from app.services.documento_compra import (
    guardar_documento_compra,
    listar_documentos_compra,
    obtener_archivo_documento_compra,
)


router = APIRouter(
    prefix="/api/compras",
    tags=["Compras - Documentos"],
)


@router.post(
    "/{movimiento_id}/documentos",
    response_model=DocumentoCompraRespuesta,
    status_code=201,
)
async def subir_documento(
    movimiento_id: int,

    tipo_documento: str = Form(...),

    numero_documento: str | None = Form(
        default=None
    ),

    observacion: str | None = Form(
        default=None
    ),

    archivo: UploadFile = File(...),

    db: Session = Depends(get_db),

    usuario: Usuario = Depends(
        requerir_permiso("movimientos.documentos.crear")
    ),
):
    ruta_guardada: Path | None = None

    try:
        respuesta, ruta_guardada = (
            await guardar_documento_compra(
                db=db,
                movimiento_id=movimiento_id,
                tipo_documento=tipo_documento,
                numero_documento=numero_documento,
                archivo=archivo,
                observacion=observacion,
                usuario_id=usuario.id,
                usuario_rol=usuario.rol,
            )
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
# LISTAR DOCUMENTOS DE UNA COMPRA
# =========================================================

@router.get(
    "/{movimiento_id}/documentos",
    response_model=DocumentosCompraListadoRespuesta,
)
def consultar_documentos_compra(
    movimiento_id: int,

    db: Session = Depends(get_db),

    usuario: Usuario = Depends(
        requerir_permiso('movimientos.documentos.ver')
    ),
):
    return listar_documentos_compra(
        db=db,
        movimiento_id=movimiento_id,
        usuario_rol=usuario.rol,
    )


# =========================================================
# VISUALIZAR / DESCARGAR DOCUMENTO
# =========================================================

@router.get(
    "/documentos/{documento_id}/archivo",
)
def obtener_archivo_documento(
    documento_id: int,

    descargar: bool = Query(
        default=False,
    ),

    db: Session = Depends(get_db),

    usuario: Usuario = Depends(
        requerir_permiso(
            "documentos.archivo.ver",
        )
    ),
):
    documento, ruta = (
        obtener_archivo_documento_compra(
            db=db,
            documento_id=documento_id,
            usuario_rol=usuario.rol,
        )
    )

    return VerifiedFileResponse(
        path=str(ruta),
        expected_sha256=documento.hash_sha256,
        expected_size=documento.tamano_bytes,
        media_type=documento.mime_type,
        filename=documento.nombre_original,
        content_disposition_type=(
            "attachment"
            if descargar
            else "inline"
        ),
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": (
                "private, no-store"
            ),
        },
    )
