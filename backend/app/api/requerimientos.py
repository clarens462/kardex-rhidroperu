from datetime import date

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)
from sqlalchemy.orm import Session
from app.schemas.compra import CatalogoProductosPagina

from app.core.dependencies import requerir_roles
from app.core.dependencies import requerir_permiso
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.requerimiento import (
    RequerimientoCatalogosRespuesta,
    RequerimientoCrear,
    RequerimientoEnviarCrear,
    RequerimientoProductoCatalogoItem,
    RequerimientoRespuesta,
    RequerimientosListadoRespuesta,
)
from app.services.requerimiento import (
    crear_requerimiento,
    enviar_requerimiento,
    listar_catalogos_requerimiento,
    listar_productos_catalogo_requerimiento,
    listar_requerimientos,
    obtener_requerimiento,
)


router = APIRouter(
    prefix="/api/requerimientos",
    tags=["Requerimientos"],
)


USUARIOS_REQUERIMIENTOS = (
    "ADMIN",
    "ALMACEN",
    "HSE",
    "CONTABILIDAD",
    "CONSULTA",
)


@router.get(
    "/catalogos",
    response_model=RequerimientoCatalogosRespuesta,
)
def consultar_catalogos(
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('catalogos.ver')
    ),
):
    return listar_catalogos_requerimiento(db)


@router.get(
    "/catalogos/productos",
    response_model=list[RequerimientoProductoCatalogoItem] | CatalogoProductosPagina,
)
def consultar_productos_catalogo(
    pagina: int = Query(default=1, ge=1),
    paginado: bool = Query(default=False),
    area_codigo: str = Query(
        min_length=1,
        max_length=30,
    ),
    almacen_codigo: str = Query(
        min_length=1,
        max_length=20,
    ),
    buscar: str | None = Query(
        default=None,
        max_length=100,
    ),
    limite: int = Query(
        default=50,
        ge=1,
        le=100,
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('catalogos.productos.ver')
    ),
):
    return listar_productos_catalogo_requerimiento(
        db,
        area_codigo=area_codigo,
        almacen_codigo=almacen_codigo,
        buscar=buscar,
        limite=limite,
        pagina=pagina,
        paginado=paginado,
    )


@router.post(
    "",
    response_model=RequerimientoRespuesta,
    status_code=201,
)
def registrar_requerimiento(
    datos: RequerimientoCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('requerimientos.crear')
    ),
):
    try:
        respuesta = crear_requerimiento(
            db,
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
    "",
    response_model=RequerimientosListadoRespuesta,
)
def consultar_requerimientos(
    estado: str | None = Query(
        default=None,
        max_length=30,
    ),
    area_codigo: str | None = Query(
        default=None,
        max_length=30,
    ),
    almacen_codigo: str | None = Query(
        default=None,
        max_length=20,
    ),
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
    buscar: str | None = Query(
        default=None,
        max_length=100,
    ),
    limite: int = Query(
        default=50,
        ge=1,
        le=100,
    ),
    offset: int = Query(
        default=0,
        ge=0,
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("requerimientos.ver")
    ),
):
    if (
        fecha_desde is not None
        and fecha_hasta is not None
        and fecha_desde > fecha_hasta
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                "fecha_desde no puede ser "
                "posterior a fecha_hasta."
            ),
        )

    return listar_requerimientos(
        db,
        usuario_id=usuario.id,
        usuario_rol=usuario.rol,
        estado=estado,
        area_codigo=area_codigo,
        almacen_codigo=almacen_codigo,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
        buscar=buscar,
        limite=limite,
        offset=offset,
    )


@router.get(
    "/{requerimiento_id}",
    response_model=RequerimientoRespuesta,
)
def consultar_requerimiento(
    requerimiento_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "requerimientos.ver",
        )
    ),
):
    return obtener_requerimiento(
        db,
        requerimiento_id=requerimiento_id,
        usuario_id=usuario.id,
        usuario_rol=usuario.rol,
    )


@router.post(
    "/{requerimiento_id}/enviar",
    response_model=RequerimientoRespuesta,
)
def enviar(
    requerimiento_id: int,
    datos: RequerimientoEnviarCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('requerimientos.enviar')
    ),
):
    try:
        respuesta = enviar_requerimiento(
            db,
            requerimiento_id=requerimiento_id,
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
