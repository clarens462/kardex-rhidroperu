from app.services.orden_compra import listar_empresas_compradoras
from app.schemas.orden_compra import EmpresaCompradoraOpcion
from io import BytesIO

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_roles, requerir_permiso
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.orden_compra import (
    OrdenCompraAccionCrear,
    OrdenCompraAccionRespuesta,
    OrdenCompraCrear,
    OrdenCompraListadoRespuesta,
    OrdenCompraRespuesta,
    OrdenCompraVersionCrear,
)
from app.services.orden_compra import (
    aprobar_orden_compra,
    crear_nueva_version_orden_compra,
    crear_orden_compra_desde_cotizacion,
    enviar_orden_compra_aprobacion,
    enviar_orden_compra_proveedor,
    registrar_aceptacion_interna_orden_compra,
    listar_ordenes_cotizacion,
    obtener_orden_compra,
)
from app.services.orden_compra_pdf import (
    generar_pdf_orden_compra,
)


router = APIRouter(
    tags=["Ordenes de compra"],
)

ROLES_GESTION = (
    "ADMIN",
    "ALMACEN",
    "HSE",
)

ROLES_LECTURA = (
    "ADMIN",
    "ALMACEN",
    "HSE",
    "CONTABILIDAD",
    "CONSULTA",
)


@router.post(
    "/api/cotizaciones/{cotizacion_id}/orden-compra",
    response_model=OrdenCompraRespuesta,
    status_code=201,
)
def crear_orden_compra(
    cotizacion_id: int,
    datos: OrdenCompraCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("cotizaciones.orden_compra.crear")
    ),
):
    try:
        respuesta = crear_orden_compra_desde_cotizacion(
            db,
            cotizacion_id=cotizacion_id,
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


@router.get(
    "/api/cotizaciones/{cotizacion_id}/ordenes-compra",
    response_model=OrdenCompraListadoRespuesta,
)
def listar_ordenes_compra(
    cotizacion_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "cotizaciones.ordenes_compra.ver",
        )
    ),
):
    return listar_ordenes_cotizacion(
        db,
        cotizacion_id=cotizacion_id,
        usuario_id=usuario.id,
        usuario_rol=usuario.rol,
    )


@router.get(
    "/api/ordenes-compra/{orden_compra_id}",
    response_model=OrdenCompraRespuesta,
)
def consultar_orden_compra(
    orden_compra_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "ordenes_compra.ver",
        )
    ),
):
    return obtener_orden_compra(
        db,
        orden_compra_id=orden_compra_id,
        usuario_id=usuario.id,
        usuario_rol=usuario.rol,
    )

@router.get(
    "/api/ordenes-compra/{orden_compra_id}/pdf",
)
def descargar_pdf_orden_compra(
    orden_compra_id: int,
    descargar: bool = Query(
        default=False
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "ordenes_compra.pdf.ver",
        )
    ),
):
    contenido, nombre = generar_pdf_orden_compra(
        db,
        orden_compra_id=orden_compra_id,
        usuario_id=usuario.id,
        usuario_rol=usuario.rol,
    )

    headers = {
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
    }

    # UAT-001: the SPA names the file itself. A Content-Disposition on a
    # PDF makes endpoint antivirus web filters (Kaspersky) replace the
    # XHR response with an empty 204, so it is only sent when requested.
    if descargar:
        headers["Content-Disposition"] = (
            f'attachment; filename="{nombre}"'
        )

    return StreamingResponse(
        BytesIO(contenido),
        media_type="application/pdf",
        headers=headers,
    )

@router.post(
    "/api/ordenes-compra/{orden_compra_id}/enviar-aprobacion",
    response_model=OrdenCompraAccionRespuesta,
)
def enviar_oc_aprobacion(
    orden_compra_id: int,
    datos: OrdenCompraAccionCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("ordenes_compra.enviar_aprobacion")
    ),
):
    try:
        out = enviar_orden_compra_aprobacion(
            db,
            orden_compra_id=orden_compra_id,
            comentario=datos.comentario,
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


@router.post(
    "/api/ordenes-compra/{orden_compra_id}/aprobar",
    response_model=OrdenCompraAccionRespuesta,
)
def aprobar_oc(
    orden_compra_id: int,
    datos: OrdenCompraAccionCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('ordenes_compra.aprobar')
    ),
):
    try:
        out = aprobar_orden_compra(
            db,
            orden_compra_id=orden_compra_id,
            comentario=datos.comentario,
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


@router.post(
    "/api/ordenes-compra/{orden_compra_id}/registrar-aceptacion",
    response_model=OrdenCompraAccionRespuesta,
)
def registrar_aceptacion_oc(
    orden_compra_id: int,
    datos: OrdenCompraAccionCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("ordenes_compra.aprobar")
    ),
):
    try:
        out = registrar_aceptacion_interna_orden_compra(
            db,
            orden_compra_id=orden_compra_id,
            comentario=datos.comentario,
            usuario_id=usuario.id,
            usuario_rol=usuario.rol,
        )
        db.commit()
        return out
    except Exception:
        db.rollback()
        raise


@router.get("/api/ordenes-compra/capacidades/aceptacion-interna")
def aceptacion_interna_disponible(
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(requerir_permiso("ordenes_compra.ver")),
):
    from app.services.proyecto_scope import modulo_contratado
    return {"disponible": not modulo_contratado(db, usuario.tenant_id, 'portal_proveedores')}


@router.post(
    "/api/ordenes-compra/{orden_compra_id}/enviar-proveedor",
    response_model=OrdenCompraAccionRespuesta,
)
def enviar_oc_proveedor(
    orden_compra_id: int,
    datos: OrdenCompraAccionCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("ordenes_compra.enviar_proveedor")
    ),
):
    try:
        out = enviar_orden_compra_proveedor(
            db,
            orden_compra_id=orden_compra_id,
            comentario=datos.comentario,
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

@router.post(
    "/api/ordenes-compra/{orden_compra_id}/nueva-version",
    response_model=OrdenCompraRespuesta,
    status_code=201,
)
def crear_nueva_version_oc(
    orden_compra_id: int,
    datos: OrdenCompraVersionCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('ordenes_compra.nueva_version')
    ),
):
    try:
        respuesta = (
            crear_nueva_version_orden_compra(
                db,
                orden_compra_id=(
                    orden_compra_id
                ),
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


@router.get('/api/cotizaciones/{cotizacion_id}/empresas-compradoras', response_model=list[EmpresaCompradoraOpcion])
def empresas_compradoras(cotizacion_id: int, db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('cotizaciones.orden_compra.crear'))):
    return listar_empresas_compradoras(db,cotizacion_id=cotizacion_id,usuario_id=usuario.id,usuario_rol=usuario.rol)
