"""UAT-007: Administración → Configuración de entregas. La autorización se evalúa en el servicio con la autoridad del perfil empresarial
(rol ADMIN y tenant.perfil.editar restringido a la organización); la organización sale siempre de la sesión, nunca de la petición."""
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.dependencies import obtener_usuario_actual
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.services import politica_aprobacion as servicio

router = APIRouter(prefix='/api/configuracion/entregas', tags=['Configuración de entregas'])


class CambioPolitica(BaseModel):
    model_config = ConfigDict(extra='forbid')
    politica: Literal['APROBACION_OBLIGATORIA', 'SIN_APROBACION_ADICIONAL']
    motivo: str = Field(min_length=10, max_length=500, pattern=r'\S')
    responsable_id: int = Field(gt=0)
    version_esperada: int = Field(ge=0)
    confirmo: bool
    clave_idempotencia: str = Field(min_length=16, max_length=64, pattern=r'^[A-Za-z0-9-]+$')


@router.get('/politica-aprobacion')
def consultar(db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return servicio.consultar(db, usuario)


@router.put('/politica-aprobacion')
def cambiar(datos: CambioPolitica, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    try:
        out = servicio.cambiar(db, usuario, datos); db.commit(); return out
    except Exception:
        db.rollback(); raise
