from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class EmpresaDatos(BaseModel):
    model_config = ConfigDict(extra='forbid')
    nombre: str = Field(min_length=2, max_length=200)
    codigo: str | None = Field(default=None, max_length=50)
    tipo: Literal['PRINCIPAL', 'VINCULADA'] = 'VINCULADA'

    @field_validator('nombre', 'codigo', mode='before')
    @classmethod
    def normalizar(cls, value, info):
        if not isinstance(value, str):
            return value
        value = ' '.join(value.split())
        if info.field_name == 'codigo':
            return value.upper() or None
        return value


class EmpresaEstado(BaseModel):
    model_config = ConfigDict(extra='forbid')
    activo: bool


class EmpresaRespuesta(EmpresaDatos):
    ruc: str | None = None
    razon_social: str | None = None
    domicilio_fiscal: str | None = None
    direccion_documentos: str | None = None
    model_config = ConfigDict(from_attributes=True)
    id: int
    activo: bool
    creado_en: datetime
    actualizado_en: datetime
