from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import obtener_usuario_actual
from app.database.connection import get_db
from app.models.almacen import Almacen
from app.models.usuario import Usuario
from app.schemas.almacen import AlmacenCrear, AlmacenEditar, AlmacenEstado, AlmacenRespuesta
from app.services.almacen import autorizar, guardar_almacen, permitido
from app.services.lecturas_peticion import reutilizar_lecturas

router = APIRouter(prefix='/api/almacenes', tags=['Maestros almacenes'])


def respuesta(db, actor, row):
    data = AlmacenRespuesta.model_validate(row)
    data.editar = permitido(db, actor, 'almacenes.editar', row.id)
    data.cambiar_estado = permitido(db, actor, 'almacenes.estado.editar', row.id)
    return data


@router.get('/capacidades')
def capacidades_almacenes(db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    from app.services.proyecto_scope import modulo_empresarial_habilitado
    enabled = modulo_empresarial_habilitado(db, actor.tenant_id)
    return {key: enabled and permitido(db, actor, code) for key, code in
            [('ver', 'almacenes.ver'), ('crear', 'almacenes.crear')]}


@router.get('/catalogo/ubigeo')
def catalogo_ubigeo(db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    # Territorial reference data (INEI ubigeo) for the location selectors: only for users who can maintain
    # warehouses or projects in a verified tenant context. No tenant data is returned.
    from fastapi import HTTPException
    from app.services.permission import tiene_permiso
    from app.services.proyecto_scope import contexto_operativo_verificado
    from app.services.ubigeo import arbol
    actor = contexto_operativo_verificado(db, actor.id)
    if not (any(permitido(db, actor, code) for code in ('almacenes.crear', 'almacenes.editar'))
            or any(tiene_permiso(db, actor, code) for code in ('proyectos.crear', 'proyectos.editar'))):
        raise HTTPException(403, 'No tienes permiso para registrar ubicaciones.')
    return arbol()


@router.get('', response_model=list[AlmacenRespuesta])
def listar_almacenes(db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    with reutilizar_lecturas(db, actor):
        autorizar(db, actor.id, 'almacenes.ver')
        return [respuesta(db, actor, row) for row in db.scalars(select(Almacen).where(
            Almacen.tenant_id == actor.tenant_id).order_by(Almacen.codigo))]


def guardar(db, actor, datos, almacen_id=None, estado=False):
    try:
        row = guardar_almacen(db, actor.id, datos, almacen_id, estado)
        db.commit()
        db.refresh(row)
        return respuesta(db, actor, row)
    except Exception:
        db.rollback()
        raise


@router.post('', response_model=AlmacenRespuesta, status_code=201)
def crear_almacen(datos: AlmacenCrear, db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    return guardar(db, actor, datos)


@router.patch('/{almacen_id}', response_model=AlmacenRespuesta)
def editar_almacen(almacen_id: int, datos: AlmacenEditar, db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    return guardar(db, actor, datos, almacen_id)


@router.patch('/{almacen_id}/estado', response_model=AlmacenRespuesta)
def estado_almacen(almacen_id: int, datos: AlmacenEstado, db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    return guardar(db, actor, datos, almacen_id, True)
