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
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_roles
from app.core.dependencies import requerir_permiso
from app.database.connection import get_db
from app.models.proveedor import Proveedor
from app.models.usuario import Usuario
from app.schemas.compra import (
    CompraProveedorCatalogoItem,
    CompraProveedorCrear,
)
from app.schemas.cotizacion import (
    CotizacionAprobarPagoCrear,
    CotizacionAprobarPagoRespuesta,
    CotizacionArchivoRespuesta,
    CotizacionCrear,
    CotizacionRespuesta,
    CotizacionesEnviarRevisionCrear,
    CotizacionesListadoRespuesta,
    CotizacionesRevisionRespuesta,
)
from app.services.catalogos_compra import crear_proveedor_compra
from app.services.cotizacion import (
    aprobar_cotizacion_pago,
    crear_cotizacion,
    enviar_cotizaciones_revision,
    guardar_archivo_cotizacion,
    listar_cotizaciones_requerimiento,
    obtener_archivo_cotizacion,
    obtener_cotizacion,
)

router = APIRouter(tags=["Cotizaciones"])
ROLES_LECTURA = ("ADMIN", "ALMACEN", "HSE", "CONTABILIDAD", "CONSULTA")
ROLES_GESTION = ("ADMIN", "ALMACEN", "HSE")
ROLES_REVISION = ("ADMIN", "CONTABILIDAD")


@router.get(
    "/api/cotizaciones/catalogos/proveedores",
    response_model=list[CompraProveedorCatalogoItem],
)
def listar_proveedores(
    buscar: str | None = Query(default=None, max_length=100),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(requerir_permiso('cotizaciones.catalogos.proveedores.ver')),
):
    stmt = select(Proveedor).where(Proveedor.estado.ilike("ACTIVO"))
    if buscar and buscar.strip():
        stmt = stmt.where(
            Proveedor.razon_social.ilike(f"%{buscar.strip()}%")
        )

    items = db.scalars(stmt.order_by(Proveedor.razon_social)).all()
    return [
        CompraProveedorCatalogoItem(id=x.id, razon_social=x.razon_social)
        for x in items
    ]


@router.post(
    "/api/cotizaciones/catalogos/proveedores",
    response_model=CompraProveedorCatalogoItem,
    status_code=201,
)
def crear_proveedor(
    datos: CompraProveedorCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(requerir_permiso("cotizaciones.catalogos.proveedores.crear")),
):
    try:
        proveedor = crear_proveedor_compra(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
        )
        db.commit()
        return CompraProveedorCatalogoItem(
            id=proveedor.id,
            razon_social=proveedor.razon_social,
        )
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.post(
    "/api/requerimientos/{requerimiento_id}/cotizaciones",
    response_model=CotizacionRespuesta,
    status_code=201,
)
def registrar_cotizacion(
    requerimiento_id: int,
    datos: CotizacionCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(requerir_permiso("requerimientos.cotizaciones.crear")),
):
    try:
        out = crear_cotizacion(
            db,
            requerimiento_id=requerimiento_id,
            datos=datos,
            usuario_id=usuario.id,
            usuario_rol=usuario.rol,
        )
        db.commit()
        return out
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.get(
    "/api/requerimientos/{requerimiento_id}/cotizaciones",
    response_model=CotizacionesListadoRespuesta,
)
def listar_cotizaciones(
    requerimiento_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(requerir_permiso(
            "requerimientos.cotizaciones.ver",
        )),
):
    return listar_cotizaciones_requerimiento(
        db,
        requerimiento_id=requerimiento_id,
        usuario_id=usuario.id,
        usuario_rol=usuario.rol,
    )


@router.post(
    "/api/requerimientos/{requerimiento_id}/cotizaciones/enviar-revision",
    response_model=CotizacionesRevisionRespuesta,
)
def enviar_revision(
    requerimiento_id: int,
    datos: CotizacionesEnviarRevisionCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(requerir_permiso('requerimientos.cotizaciones.enviar_revision')),
):
    try:
        out = enviar_cotizaciones_revision(
            db,
            requerimiento_id=requerimiento_id,
            datos=datos,
            usuario_id=usuario.id,
            usuario_rol=usuario.rol,
        )
        db.commit()
        return out
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.get(
    "/api/cotizaciones/{cotizacion_id}",
    response_model=CotizacionRespuesta,
)
def consultar_cotizacion(
    cotizacion_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(requerir_permiso(
            "cotizaciones.ver",
        )),
):
    return obtener_cotizacion(
        db,
        cotizacion_id=cotizacion_id,
        usuario_id=usuario.id,
        usuario_rol=usuario.rol,
    )


@router.post(
    "/api/cotizaciones/{cotizacion_id}/archivo",
    response_model=CotizacionArchivoRespuesta,
    status_code=201,
)
async def subir_archivo(
    cotizacion_id: int,
    observacion: str | None = Form(default=None),
    archivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(requerir_permiso("cotizaciones.archivo.crear")),
):
    ruta_guardada: Path | None = None
    try:
        out, ruta_guardada = await guardar_archivo_cotizacion(
            db,
            cotizacion_id=cotizacion_id,
            archivo=archivo,
            observacion=observacion,
            usuario_id=usuario.id,
            usuario_rol=usuario.rol,
        )
        db.commit()
        return out
    except HTTPException:
        db.rollback()
        if ruta_guardada is not None:
            ruta_guardada.unlink(missing_ok=True)
        raise
    except Exception:
        db.rollback()
        if ruta_guardada is not None:
            ruta_guardada.unlink(missing_ok=True)
        raise


@router.get(
    "/api/cotizaciones/{cotizacion_id}/archivo",
)
def ver_archivo(
    cotizacion_id: int,
    descargar: bool = Query(default=False),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(requerir_permiso(
            "cotizaciones.archivo.ver",
        )),
):
    archivo, ruta = obtener_archivo_cotizacion(
        db,
        cotizacion_id=cotizacion_id,
        usuario_id=usuario.id,
        usuario_rol=usuario.rol,
    )

    return VerifiedFileResponse(
        path=str(ruta),
        expected_sha256=archivo.hash_sha256,
        expected_size=archivo.tamano_bytes,
        media_type=archivo.mime_type,
        filename=archivo.nombre_original,
        content_disposition_type=("attachment" if descargar else "inline"),
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.post(
    "/api/cotizaciones/{cotizacion_id}/aprobar-pago",
    response_model=CotizacionAprobarPagoRespuesta,
)
def aprobar_para_pago(
    cotizacion_id: int,
    datos: CotizacionAprobarPagoCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('cotizaciones.aprobar_pago')
    ),
):
    try:
        out = aprobar_cotizacion_pago(
            db,
            cotizacion_id=cotizacion_id,
            datos=datos,
            usuario_id=usuario.id,
            usuario_rol=usuario.rol,
        )

        db.commit()
        return out

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise
