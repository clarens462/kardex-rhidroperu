from typing import Literal
from datetime import datetime
import re

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.ubicacion import UbicacionDatos, UbicacionRespuesta


class AlmacenDatos(UbicacionDatos):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    codigo: str = Field(min_length=1, max_length=20)
    nombre: str = Field(min_length=2, max_length=150)
    rol_operativo: Literal['PRINCIPAL', 'EPP', 'BOTIQUIN', 'KIT', 'HSE_GENERAL'] | None = None
    codigo_establecimiento_sunat: str | None = Field(default=None, pattern=r'^[0-9]{4}$')

    @field_validator('codigo', 'nombre', mode='before')
    @classmethod
    def limpiar(cls, value, info):
        if not isinstance(value, str):
            return value
        if any(ord(c) < 32 for c in value):
            raise ValueError('No se permiten caracteres de control.')
        value = ' '.join(value.split())
        if info.field_name == 'codigo':
            value = value.upper()
            if not re.fullmatch(r'[A-Z0-9][A-Z0-9_-]*', value):
                raise ValueError('Usa letras, números, guion o guion bajo.')
        return value


class AlmacenCrear(AlmacenDatos):
    codigo: str | None = Field(default=None, max_length=20)
    generar_codigo: bool = False
    activo: bool = True

    @model_validator(mode='after')
    def codigo_requerido(self):
        if not self.generar_codigo and not self.codigo:
            raise ValueError('Escribe un código o elige generación automática.')
        if self.generar_codigo and self.codigo:
            raise ValueError('No combines código manual y generación automática.')
        return self


class AlmacenEditar(AlmacenDatos):
    actualizado_en: datetime


class AlmacenEstado(BaseModel):
    model_config = ConfigDict(extra='forbid')
    activo: bool
    actualizado_en: datetime


class AlmacenRespuesta(AlmacenDatos, UbicacionRespuesta):
    model_config = ConfigDict(from_attributes=True)

    @model_validator(mode='after')
    def ubicacion_consistente(self):
        return self  # stored rows are DB-constrained; a later catalogue update must not hide them

    activo: bool
    id: int
    rol_operativo: str | None = None
    rol_efectivo: str | None = None
    creado_en: datetime
    actualizado_en: datetime
    editar: bool = False
    cambiar_estado: bool = False
