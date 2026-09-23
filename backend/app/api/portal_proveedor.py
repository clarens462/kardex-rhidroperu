from io import BytesIO

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.dependencies import (
    requerir_usuario_proveedor,
)
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.portal_proveedor import (
    OrdenCompraProveedorAccionRespuesta,
    OrdenCompraProveedorListadoRespuesta,
    OrdenCompraProveedorRespuesta,
    OrdenCompraProveedorRespuestaCrear,
    OrdenCompraProveedorVistaRespuesta,
)
from app.services.portal_proveedor import (
    generar_pdf_orden_proveedor,
    listar_ordenes_proveedor,
    marcar_orden_vista_proveedor,
    obtener_orden_proveedor,
    responder_orden_proveedor,
)


router = APIRouter(
    prefix="/api/proveedor",
    tags=["Portal proveedor"],
)


@router.get(
    "/ordenes-compra",
    response_model=(
        OrdenCompraProveedorListadoRespuesta
    ),
)
def listar_mis_ordenes(
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_usuario_proveedor
    ),
):
    return listar_ordenes_proveedor(
        db,
        usuario=usuario,
    )


@router.get(
    "/ordenes-compra/{orden_compra_id}",
    response_model=OrdenCompraProveedorRespuesta,
)
def consultar_mi_orden(
    orden_compra_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_usuario_proveedor
    ),
):
    return obtener_orden_proveedor(
        db,
        orden_compra_id=orden_compra_id,
        usuario=usuario,
    )


@router.post(
    "/ordenes-compra/{orden_compra_id}/ver",
    response_model=(
        OrdenCompraProveedorVistaRespuesta
    ),
)
def marcar_mi_orden_vista(
    orden_compra_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_usuario_proveedor
    ),
):
    try:
        respuesta = marcar_orden_vista_proveedor(
            db,
            orden_compra_id=orden_compra_id,
            usuario=usuario,
        )
        db.commit()
        return respuesta
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.post(
    "/ordenes-compra/{orden_compra_id}/responder",
    response_model=(
        OrdenCompraProveedorAccionRespuesta
    ),
)
def responder_mi_orden(
    orden_compra_id: int,
    datos: OrdenCompraProveedorRespuestaCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_usuario_proveedor
    ),
):
    try:
        respuesta = responder_orden_proveedor(
            db,
            orden_compra_id=orden_compra_id,
            datos=datos,
            usuario=usuario,
        )
        db.commit()
        return respuesta
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.get(
    "/ordenes-compra/{orden_compra_id}/pdf",
)
def ver_pdf_mi_orden(
    orden_compra_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_usuario_proveedor
    ),
):
    contenido, nombre = generar_pdf_orden_proveedor(
        db,
        orden_compra_id=orden_compra_id,
        usuario=usuario,
    )

    return StreamingResponse(
        BytesIO(contenido),
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'inline; filename="{nombre}"'
            ),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
