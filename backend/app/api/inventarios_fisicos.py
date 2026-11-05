from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)
from sqlalchemy.orm import Session

from app.core.dependencies import obtener_usuario_actual, requerir_permiso, requerir_roles
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.inventario_fisico import (
    InventarioCerrarCrear,
    InventarioConteosGuardar,
    InventarioFisicoCrear,
    InventarioFisicoListado,
    InventarioFisicoRespuesta,
)
from app.services.cierre_inventario import (
    cerrar_inventario_fisico,
)
from app.services.inventario_fisico import (
    analizar_inventario_fisico,
    cancelar_inventario_fisico,
    crear_inventario_fisico,
    guardar_conteos_inventario,
    iniciar_inventario_fisico,
    listar_inventarios_fisicos,
    obtener_inventario_fisico,
    volver_a_conteo_inventario,
)


router = APIRouter(
    prefix="/api/inventarios-fisicos",
    tags=["Inventarios fisicos"],
)


@router.get(
    "",
    response_model=InventarioFisicoListado,
)
def listar_inventarios(
    almacen_codigo: str | None = Query(
        default=None,
        max_length=20,
    ),
    estado: str | None = Query(
        default=None,
        max_length=20,
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "inventarios_fisicos.ver"
        )
    ),
):
    return listar_inventarios_fisicos(
        db=db,
        usuario_rol=usuario.rol,
        almacen_codigo=almacen_codigo,
        estado=estado,
    )


CAPACIDADES_INVENTARIO = (
    "inventarios_fisicos.ver", "inventarios_fisicos.crear", "inventarios_fisicos.iniciar",
    "inventarios_fisicos.conteos.editar", "inventarios_fisicos.analizar", "inventarios_fisicos.volver_conteo",
    "inventarios_fisicos.cancelar", "inventarios_fisicos.cerrar.simular", "inventarios_fisicos.cerrar",
    "positivos.simular", "positivos.crear", "negativos.simular", "negativos.crear",
)


@router.get(
    "/capacidades",
    response_model=dict[str, bool],
)
def capacidades_inventario(
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(obtener_usuario_actual),
):
    """Effective capabilities of the signed-in user, so the UI only offers usable actions. Every action keeps its own guard."""
    from app.services.permission import contexto_permiso_catalogo, tiene_permiso
    return {codigo: bool(tiene_permiso(db, usuario, codigo, **contexto_permiso_catalogo(db, usuario, codigo)))
            for codigo in CAPACIDADES_INVENTARIO}


@router.get(
    "/{inventario_id}",
    response_model=InventarioFisicoRespuesta,
)
def obtener_inventario(
    inventario_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "inventarios_fisicos.ver",
        )
    ),
):
    return obtener_inventario_fisico(
        db=db,
        inventario_id=inventario_id,
        usuario_rol=usuario.rol,
    )


@router.post(
    "",
    response_model=InventarioFisicoRespuesta,
    status_code=201,
)
def crear_inventario(
    datos: InventarioFisicoCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('inventarios_fisicos.crear')
    ),
):
    try:
        respuesta = crear_inventario_fisico(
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


@router.post(
    "/{inventario_id}/iniciar",
    response_model=InventarioFisicoRespuesta,
)
def iniciar_inventario(
    inventario_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('inventarios_fisicos.iniciar')
    ),
):
    try:
        respuesta = iniciar_inventario_fisico(
            db=db,
            inventario_id=inventario_id,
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


@router.put(
    "/{inventario_id}/conteos",
    response_model=InventarioFisicoRespuesta,
)
def guardar_conteos(
    inventario_id: int,
    datos: InventarioConteosGuardar,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("inventarios_fisicos.conteos.editar")
    ),
):
    try:
        respuesta = guardar_conteos_inventario(
            db=db,
            inventario_id=inventario_id,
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


@router.post(
    "/{inventario_id}/analizar",
    response_model=InventarioFisicoRespuesta,
)
def analizar_inventario(
    inventario_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("inventarios_fisicos.analizar")
    ),
):
    try:
        respuesta = analizar_inventario_fisico(
            db=db,
            inventario_id=inventario_id,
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


@router.post(
    "/{inventario_id}/volver-conteo",
    response_model=InventarioFisicoRespuesta,
)
def volver_conteo(
    inventario_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('inventarios_fisicos.volver_conteo')
    ),
):
    try:
        respuesta = volver_a_conteo_inventario(
            db=db,
            inventario_id=inventario_id,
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


@router.post(
    "/{inventario_id}/cancelar",
    response_model=InventarioFisicoRespuesta,
)
def cancelar_inventario(
    inventario_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('inventarios_fisicos.cancelar')
    ),
):
    try:
        respuesta = cancelar_inventario_fisico(
            db=db,
            inventario_id=inventario_id,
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

@router.post(
    "/{inventario_id}/cerrar/simular",
    response_model=InventarioFisicoRespuesta,
)
def simular_cierre_inventario(
    inventario_id: int,
    datos: InventarioCerrarCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('inventarios_fisicos.cerrar.simular')
    ),
):
    try:
        respuesta = cerrar_inventario_fisico(
            db=db,
            inventario_id=inventario_id,
            datos=datos,
            usuario_id=usuario.id,
            usuario_rol=usuario.rol,
        simular=True,
        )

        db.rollback()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


@router.post(
    "/{inventario_id}/cerrar",
    response_model=InventarioFisicoRespuesta,
)
def cerrar_inventario(
    inventario_id: int,
    datos: InventarioCerrarCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('inventarios_fisicos.cerrar')
    ),
):
    try:
        respuesta = cerrar_inventario_fisico(
            db=db,
            inventario_id=inventario_id,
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
