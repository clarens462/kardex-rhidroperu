"""UAT-010: Maestros → Áreas de la empresa. La autorización se evalúa en el servicio (areas.ver; rol ADMIN y areas.gestionar para
escribir) y la organización sale siempre de la sesión, nunca de la petición. Las escrituras son transaccionales: o todo o nada."""
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.dependencies import obtener_usuario_actual
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.services import alcance_requerimientos as alcance
from app.services import areas_organizacionales as servicio

router = APIRouter(prefix='/api/areas', tags=['Áreas de la empresa'])


class AreaCrear(BaseModel):
    model_config = ConfigDict(extra='forbid')
    codigo: str = Field(min_length=2, max_length=50)
    nombre: str = Field(min_length=2, max_length=150)
    descripcion: str | None = Field(default=None, max_length=500)
    area_superior_id: int | None = Field(default=None, gt=0)
    responsable_trabajador_id: int | None = Field(default=None, gt=0)


class AreaEditar(BaseModel):
    """El código no se edita: es fijo después de crear el área."""
    model_config = ConfigDict(extra='forbid')
    nombre: str = Field(min_length=2, max_length=150)
    descripcion: str | None = Field(default=None, max_length=500)
    area_superior_id: int | None = Field(default=None, gt=0)
    responsable_trabajador_id: int | None = Field(default=None, gt=0)


class EstadoArea(BaseModel):
    model_config = ConfigDict(extra='forbid')
    activo: bool
    motivo: str | None = Field(default=None, max_length=300)


class Trabajadores(BaseModel):
    model_config = ConfigDict(extra='forbid')
    trabajador_ids: list[int] = Field(min_length=1, max_length=200)


class AreaDestino(BaseModel):
    model_config = ConfigDict(extra='forbid')
    area_id: int = Field(gt=0)


class ConfiguracionNueva(BaseModel):
    model_config = ConfigDict(extra='forbid')
    codigo: str = Field(min_length=1, max_length=30)


class ConfiguracionExistente(BaseModel):
    model_config = ConfigDict(extra='forbid')
    configuracion_id: int = Field(gt=0)


class AlcanceRequerimientos(BaseModel):
    """UAT-010B: «Solo usuarios de esta área». El motivo es obligatorio y va a auditoría."""
    model_config = ConfigDict(extra='forbid')
    solo_usuarios_area: bool
    motivo: str = Field(min_length=5, max_length=300)


class Excepcion(BaseModel):
    """UAT-010B: excepción para pedir a nombre de esta área (o de toda la empresa) sin pertenecer a ella."""
    model_config = ConfigDict(extra='forbid')
    usuario_id: int = Field(gt=0)
    toda_la_empresa: bool = False
    motivo: str = Field(min_length=5, max_length=300)


def _escribir(db, fn, *args):
    try:
        out = fn(db, *args); db.commit(); return out
    except Exception:
        db.rollback(); raise


@router.get('/capacidades')
def capacidades(db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return servicio.capacidades(db, usuario.id)


@router.get('')
def listar(db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return servicio.listar(db, usuario.id)


@router.get('/trabajadores')
def trabajadores(buscar: str | None = Query(default=None, max_length=100), alcance: Literal['sin_area', 'todos'] = 'sin_area',
                 db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return servicio.trabajadores_candidatos(db, usuario.id, buscar, alcance)


@router.get('/configuraciones-sin-area')
def configuraciones_sin_area(db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return servicio.configuraciones_sin_area(db, usuario.id)


@router.get('/usuarios/{usuario_id}/permisos-efectivos')
def permisos_efectivos(usuario_id: int, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return servicio.permisos_efectivos(db, usuario.id, usuario_id)


@router.put('/usuarios/{usuario_id}/area')
def cambiar_area_usuario(usuario_id: int, datos: AreaDestino, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return _escribir(db, servicio.cambiar_area_usuario, usuario.id, usuario_id, datos.area_id)


@router.get('/{area_id}')
def detalle(area_id: int, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return servicio.detalle(db, usuario.id, area_id)


@router.get('/{area_id}/comprobacion-desactivar')
def comprobacion(area_id: int, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return servicio.comprobacion(db, usuario.id, area_id)


@router.post('', status_code=201)
def crear(datos: AreaCrear, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return _escribir(db, servicio.crear, usuario.id, datos)


@router.patch('/{area_id}')
def editar(area_id: int, datos: AreaEditar, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return _escribir(db, servicio.editar, usuario.id, area_id, datos)


@router.post('/{area_id}/estado')
def cambiar_estado(area_id: int, datos: EstadoArea, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return _escribir(db, servicio.cambiar_estado, usuario.id, area_id, datos.activo, datos.motivo)


@router.post('/{area_id}/trabajadores')
def asignar_trabajadores(area_id: int, datos: Trabajadores, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return _escribir(db, servicio.asignar_trabajadores, usuario.id, area_id, datos.trabajador_ids)


@router.delete('/{area_id}/trabajadores/{trabajador_id}')
def quitar_trabajador(area_id: int, trabajador_id: int, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return _escribir(db, servicio.quitar_trabajador, usuario.id, area_id, trabajador_id)


@router.post('/{area_id}/configuracion', status_code=201)
def crear_configuracion(area_id: int, datos: ConfiguracionNueva, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return _escribir(db, servicio.crear_configuracion, usuario.id, area_id, datos.codigo)


@router.post('/{area_id}/configuracion/vincular')
def vincular_configuracion(area_id: int, datos: ConfiguracionExistente, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return _escribir(db, servicio.vincular_configuracion, usuario.id, area_id, datos.configuracion_id)


# UAT-010B: quién puede pedir a nombre del área. Autoriza alcance_requerimientos (ADMIN, areas.gestionar y almacenes.editar).
@router.put('/{area_id}/configuracion/alcance')
def fijar_alcance(area_id: int, datos: AlcanceRequerimientos, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return _escribir(db, alcance.fijar_politica, usuario.id, area_id, datos.solo_usuarios_area, datos.motivo)


@router.get('/{area_id}/excepciones/candidatos')
def candidatos_excepcion(area_id: int, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return alcance.candidatos(db, usuario.id, area_id)


@router.post('/{area_id}/excepciones')
def otorgar_excepcion(area_id: int, datos: Excepcion, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return _escribir(db, alcance.otorgar_excepcion, usuario.id, area_id, datos.usuario_id, datos.toda_la_empresa, datos.motivo)


@router.post('/{area_id}/excepciones/revocar')
def revocar_excepcion(area_id: int, datos: Excepcion, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return _escribir(db, alcance.revocar_excepcion, usuario.id, area_id, datos.usuario_id, datos.toda_la_empresa, datos.motivo)
