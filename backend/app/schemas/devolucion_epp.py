from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class DevolucionEPPCrear(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    entrega_detalle_id: int = Field(gt=0)
    consumo_fifo_id: int = Field(gt=0)
    cantidad: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    fecha: date
    motivo: str = Field(min_length=3, max_length=2000)
    condicion: Literal['BUENO', 'USADO', 'DANADO', 'INUTILIZABLE']
    clave: UUID


class InspeccionDevolucionCrear(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    fecha: date
    resultado: Literal['APTO', 'NO_APTO']
    observaciones: str = Field(min_length=3, max_length=2000)
    destino: str = Field(min_length=3, max_length=2000)


class PoliticaReusoGuardar(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    permitido: bool
    condiciones_categoria: str = Field(min_length=3, max_length=2000)
    condiciones_fabricante: str = Field(min_length=3, max_length=2000)


class DevolucionEPPAnular(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    motivo: str = Field(min_length=3, max_length=2000)


class ReincorporacionEPPCrear(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    fecha: date
    clave: UUID
    observacion: str = Field(default='', max_length=2000)
