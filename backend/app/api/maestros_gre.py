"""UAT-005: datos permanentes de la GRE en los maestros (peso bruto por unidad de producto y establecimiento SUNAT de un proyecto).
Cada ruta exige su permiso de maestro existente; no hay permisos nuevos."""
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_permiso
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.proyecto import ProyectoRespuesta
from app.services import maestros_gre as servicio

router = APIRouter(prefix='/api/maestros-gre', tags=['Datos GRE en maestros'])


class PesoProducto(BaseModel):
    model_config = ConfigDict(extra='forbid')
    peso_bruto_unitario: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=6)
    unidad_peso_bruto: Literal['KGM', 'TNE'] | None = None


class EstablecimientoProyecto(BaseModel):
    model_config = ConfigDict(extra='forbid')
    codigo_establecimiento_sunat: str | None = Field(default=None, pattern=r'^[0-9]{4}$')


class RecepcionProyecto(BaseModel):
    """UAT-008: condición fiscal del lugar y punto de recepción interno. None = sin clasificar (comportamiento de UAT-005)."""
    model_config = ConfigDict(extra='forbid')
    clasificacion_ubicacion: Literal['ESTABLECIMIENTO_PROPIO', 'OBRA_CLIENTE', 'PUNTO_OPERATIVO', 'OTRO'] | None = None
    codigo_establecimiento_sunat: str | None = Field(default=None, pattern=r'^[0-9]{4}$')
    punto_recepcion: str | None = Field(default=None, max_length=120)


def _tx(db, fn):
    try:
        out = fn(); db.commit(); return out
    except Exception:
        db.rollback(); raise


@router.get('/productos/{producto_id}/peso')
def obtener_peso(producto_id: int = Path(gt=0), db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('catalogos.productos.ver'))):
    return servicio.obtener_peso(db, usuario, producto_id)


@router.put('/productos/{producto_id}/peso')
def guardar_peso(datos: PesoProducto, producto_id: int = Path(gt=0), db: Session = Depends(get_db),
                 usuario: Usuario = Depends(requerir_permiso('catalogos.productos.crear'))):
    return _tx(db, lambda: servicio.guardar_peso(db, usuario, producto_id, datos.peso_bruto_unitario, datos.unidad_peso_bruto))


@router.put('/proyectos/{proyecto_id}/establecimiento', response_model=ProyectoRespuesta)
def guardar_establecimiento(datos: EstablecimientoProyecto, proyecto_id: int = Path(gt=0), db: Session = Depends(get_db),
                            usuario: Usuario = Depends(requerir_permiso('proyectos.editar'))):
    def hacer():
        p = servicio.guardar_establecimiento(db, usuario, proyecto_id, datos.codigo_establecimiento_sunat)
        return ProyectoRespuesta.model_validate(p)
    return _tx(db, hacer)


@router.put('/proyectos/{proyecto_id}/recepcion', response_model=ProyectoRespuesta)
def guardar_recepcion(datos: RecepcionProyecto, proyecto_id: int = Path(gt=0), db: Session = Depends(get_db),
                      usuario: Usuario = Depends(requerir_permiso('proyectos.editar'))):
    def hacer():
        p = servicio.guardar_recepcion(db, usuario, proyecto_id, datos.clasificacion_ubicacion, datos.codigo_establecimiento_sunat, datos.punto_recepcion)
        return ProyectoRespuesta.model_validate(p)
    return _tx(db, hacer)
