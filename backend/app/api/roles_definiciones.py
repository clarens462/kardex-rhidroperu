"""Tenant role definitions only; no grants, membership or V2 policy activation."""
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.dependencies import obtener_usuario_actual
from app.database.connection import get_db
from app.models.authorization import Tenant
from app.models.usuario import Usuario
from app.services import roles_definiciones as service

router = APIRouter(prefix='/api/v2/roles', tags=['Definiciones de roles'])


class RolRespuesta(BaseModel):
    id: int
    tenant_id: int
    codigo: str
    nombre: str
    activo: bool
    origen: str
    actualizado_en: datetime


class CatalogoRespuesta(BaseModel):
    roles: list[RolRespuesta]
    puede_crear: bool
    puede_editar: bool


class CrearRol(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    codigo: str = Field(min_length=1, max_length=50, pattern=r'^[A-Za-z][A-Za-z0-9_-]*$')
    nombre: str = Field(min_length=1, max_length=100)
    motivo: str = Field(min_length=1, max_length=500)


class EditarRol(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    nombre: str = Field(min_length=1, max_length=100)
    motivo: str = Field(min_length=1, max_length=500)
    esperado_actualizado_en: AwareDatetime


def capacidad(db, usuario, codigo):
    try:
        service._autorizar(db, usuario.id, codigo)
        return True
    except HTTPException as error:
        if error.status_code != 403:
            raise
        return False


@router.get('', response_model=CatalogoRespuesta)
def listar(db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    roles = service.listar_roles(db, actor_id=usuario.id)
    return dict(roles=roles, puede_crear=capacidad(db, usuario, 'roles.crear'),
                puede_editar=capacidad(db, usuario, 'roles.editar'))


@router.get('/{rol_id}', response_model=RolRespuesta)
def detalle(rol_id: int = Path(gt=0), db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return service.obtener_rol(db, actor_id=usuario.id, rol_id=rol_id)


def guardar(db, usuario, operation, **datos):
    try:
        # Serialize definition mutations within the authenticated tenant only.
        db.scalar(select(Tenant).where(Tenant.id == usuario.tenant_id).with_for_update())
        result = operation(db, actor_id=usuario.id, **datos)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


@router.post('', response_model=RolRespuesta, status_code=201)
def crear(datos: CrearRol, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return guardar(db, usuario, service.crear_rol, **datos.model_dump())


@router.patch('/{rol_id}', response_model=RolRespuesta)
def editar(datos: EditarRol, rol_id: int = Path(gt=0), db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return guardar(db, usuario, service.actualizar_rol, rol_id=rol_id, **datos.model_dump())


@router.post('/{rol_id}/copiar', response_model=RolRespuesta, status_code=201)
def copiar(datos: CrearRol, rol_id: int = Path(gt=0), db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return guardar(db, usuario, service.copiar_definicion, origen_rol_id=rol_id, **datos.model_dump())


# E2-C2A uses its own administrative capabilities; roles.editar is insufficient.
from app.services import roles_capacidades as role_permissions

class ConfigurarCapacidades(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    codigos: list[str] = Field(max_length=500)
    esperado_actualizado_en: AwareDatetime
    motivo: str = Field(min_length=1, max_length=500)

@router.get('/catalogo/capacidades')
def catalogo_capacidades(db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return role_permissions.catalogo(db, actor_id=usuario.id)

@router.get('/{rol_id}/capacidades')
def capacidades_rol(rol_id: int = Path(gt=0), db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return role_permissions.consultar(db, actor_id=usuario.id, rol_id=rol_id)

@router.put('/{rol_id}/capacidades')
def configurar_capacidades(datos: ConfigurarCapacidades, rol_id: int = Path(gt=0),
                          db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return guardar(db, usuario, role_permissions.actualizar, rol_id=rol_id, **datos.model_dump())
