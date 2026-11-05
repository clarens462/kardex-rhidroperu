from datetime import date

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_permiso, requerir_roles
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.control_documentario import (
    ControlDocumentarioRespuesta,
    RevisionDocumentalCrear,
    RevisionDocumentalRespuesta,
)
from app.services.control_documentario import (
    listar_control_documentario,
    revisar_documentacion_compra,
)


router = APIRouter(
    prefix="/api/compras/documentacion",
    tags=["Compras - Control documentario"],
)


@router.get(
    "",
    response_model=ControlDocumentarioRespuesta,
)
def consultar_control_documentario(
    estado: str | None = Query(
        default=None
    ),
    area: str | None = Query(
        default=None
    ),
    proveedor_id: int | None = Query(
        default=None,
        ge=1,
    ),
    fecha_desde: date | None = Query(
        default=None
    ),
    fecha_hasta: date | None = Query(
        default=None
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "movimientos.documentos.ver"
        )
    ),
):
    return listar_control_documentario(
        db=db,
        usuario_rol=usuario.rol,
        estado=estado,
        area=area,
        proveedor_id=proveedor_id,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
    )


@router.patch(
    "/{movimiento_id}/revision",
    response_model=RevisionDocumentalRespuesta,
)
def revisar_documentacion(
    movimiento_id: int,
    datos: RevisionDocumentalCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("movimientos.revision.editar")
    ),
):
    try:
        respuesta = (
            revisar_documentacion_compra(
                db=db,
                movimiento_id=movimiento_id,
                datos=datos,
                usuario_id=usuario.id,
                usuario_rol=usuario.rol,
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