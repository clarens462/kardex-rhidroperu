from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import obtener_usuario_actual
from app.database.connection import get_db
from app.models.almacen import Almacen
from app.models.usuario import Usuario
from app.schemas.almacen import AlmacenCrear, AlmacenEditar, AlmacenEstado, AlmacenRespuesta
from app.services.almacen import autorizar, guardar_almacen, permitido
from app.services.lecturas_peticion import reutilizar_lecturas
from app.services.permission import resolver_rol_efectivo

from pydantic import BaseModel, ConfigDict, Field
from app.services.almacen_operativo import ROLES, almacen_por_rol, rol_almacen
router = APIRouter(prefix='/api/almacenes', tags=['Maestros almacenes'])


def respuesta(db, actor, row):
    data = AlmacenRespuesta.model_validate(row)
    data.rol_efectivo = rol_almacen(row)
    data.rol_operativo = None if row.rol_operativo == 'SIN_FUNCION' else row.rol_operativo
    data.editar = permitido(db, actor, 'almacenes.editar', row.id)
    data.cambiar_estado = permitido(db, actor, 'almacenes.estado.editar', row.id)
    return data


def usuario_interno(db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)) -> Usuario:
    """Configuración interna de la organización: la identidad externa del proveedor no la consulta; su portal tiene rutas propias."""
    try:
        rol = resolver_rol_efectivo(db, actor)
    except ValueError:
        raise HTTPException(status_code=403, detail='Identidad organizacional invalida.')
    if rol == 'PROVEEDOR':
        raise HTTPException(status_code=403, detail='No tiene permisos para realizar esta operación.')
    return actor


@router.get('/operativos')
def almacenes_operativos(db: Session = Depends(get_db), actor: Usuario = Depends(usuario_interno)):
    """Solo la organización del usuario: qué almacén cumple cada función, para que las pantallas no fijen códigos."""
    return {rol: (dict(id=a.id, codigo=a.codigo, nombre=a.nombre) if (a := almacen_por_rol(db, rol)) is not None and a.activo else None) for rol in ROLES}


@router.get('/modulos')
def modulos_organizacion(db: Session = Depends(get_db), actor: Usuario = Depends(usuario_interno)):
    """Solo su organización: qué secciones contrató, para que el menú no ofrezca lo que la API rechazará."""
    from app.services.proyecto_scope import modulo_contratado
    return {m: bool(modulo_contratado(db, actor.tenant_id, m)) for m in ('gre', 'adjuntos', 'inventario_fisico', 'hse', 'portal_proveedores')}


class AreaCrear(BaseModel):
    model_config = ConfigDict(extra='forbid')
    codigo: str = Field(min_length=1, max_length=30)
    nombre: str = Field(min_length=2, max_length=120)


class AreaEditar(BaseModel):
    model_config = ConfigDict(extra='forbid')
    nombre: str = Field(min_length=2, max_length=120)
    habilitada: bool


class AreaAsociar(BaseModel):
    model_config = ConfigDict(extra='forbid')
    activo: bool
    catalogo_abierto: bool


class AreaProductos(BaseModel):
    model_config = ConfigDict(extra='forbid')
    producto_ids: list[int] = Field(max_length=2000)


@router.get('/areas-requerimiento/capacidades')
def areas_capacidades(db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    from app.services.areas_requerimiento import puede_gestionar
    return dict(gestionar=bool(puede_gestionar(db, actor)))


@router.get('/areas-requerimiento')
def areas_listar(db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    from app.services import areas_requerimiento as s
    return s.listar(db, actor.id)


def _guardar_area(db, funcion, *args):
    try:
        out = funcion(db, *args); db.commit(); return out
    except Exception:
        db.rollback(); raise


@router.post('/areas-requerimiento', status_code=201)
def areas_crear(datos: AreaCrear, db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    from app.services import areas_requerimiento as s
    return dict(id=_guardar_area(db, s.crear, actor.id, datos.codigo, datos.nombre))


@router.patch('/areas-requerimiento/{area_id}')
def areas_editar(area_id: int, datos: AreaEditar, db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    from app.services import areas_requerimiento as s
    _guardar_area(db, s.editar, actor.id, area_id, datos.nombre, datos.habilitada); return dict(ok=True)


@router.put('/areas-requerimiento/{area_id}/almacenes/{almacen_id}')
def areas_asociar(area_id: int, almacen_id: int, datos: AreaAsociar, db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    from app.services import areas_requerimiento as s
    _guardar_area(db, s.asociar, actor.id, area_id, almacen_id, datos.activo, datos.catalogo_abierto); return dict(ok=True)


@router.put('/areas-requerimiento/{area_id}/almacenes/{almacen_id}/productos')
def areas_productos(area_id: int, almacen_id: int, datos: AreaProductos, db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    from app.services import areas_requerimiento as s
    _guardar_area(db, s.fijar_productos, actor.id, area_id, almacen_id, datos.producto_ids); return dict(ok=True)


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
