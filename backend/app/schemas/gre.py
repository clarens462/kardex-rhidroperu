from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.entrega import EntregaDetalleCrear
from app.schemas.ubicacion import UbicacionDatos


def _texto(value):
    if not isinstance(value, str):
        return value
    if any(ord(c) < 32 for c in value):
        raise ValueError('No se permiten caracteres de control.')
    return ' '.join(value.split()) or None


class Estricto(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class ConductorDatos(Estricto):
    tipo_documento: Literal['1', '4', '7', 'A']
    numero_documento: str = Field(min_length=1, max_length=15, pattern=r'^[A-Za-z0-9]+$')
    nombres: str = Field(min_length=1, max_length=150)
    apellidos: str = Field(min_length=1, max_length=150)
    licencia: str = Field(min_length=5, max_length=20, pattern=r'^[A-Za-z0-9-]+$')
    activo: bool = True

    @field_validator('nombres', 'apellidos', mode='before')
    @classmethod
    def limpiar(cls, value):
        return _texto(value)


class VehiculoDatos(Estricto):
    placa: str = Field(min_length=5, max_length=8)
    descripcion: str | None = Field(default=None, max_length=150)
    conductor_habitual_id: int | None = Field(default=None, gt=0)
    activo: bool = True

    @field_validator('placa', mode='before')
    @classmethod
    def normalizar_placa(cls, value):
        if not isinstance(value, str):
            return value
        value = value.upper().replace('-', '').replace(' ', '')
        if not value.isalnum():
            raise ValueError('La placa solo admite letras y números.')
        return value


class SerieDatos(Estricto):
    empresa_id: int = Field(gt=0)
    serie: str = Field(pattern=r'^T[A-Z0-9]{3}$')


class TerceroDatos(UbicacionDatos):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    tipo_documento: Literal['1', '4', '6', '7', 'A']
    numero_documento: str = Field(min_length=1, max_length=15)
    razon_social: str = Field(min_length=2, max_length=250)

    @model_validator(mode='after')
    def ubicacion_obligatoria(self):
        if self.ubigeo is None:
            raise ValueError('Indica la dirección y el distrito de llegada del destinatario.')
        return self


class TransportistaDatos(Estricto):
    ruc: str = Field(pattern=r'^[0-9]{11}$')
    razon_social: str = Field(min_length=2, max_length=250)


class EntregaGre(Estricto):
    """The same materials the delivery form already selects; proyecto_id is the cost imputation."""
    fecha: date
    proyecto_id: int | None = Field(default=None, gt=0)
    observacion: str | None = Field(default=None, max_length=500)
    detalles: list[EntregaDetalleCrear] = Field(min_length=1)


class GrePreparar(Estricto):
    clave_idempotencia: str = Field(min_length=8, max_length=64, pattern=r'^[A-Za-z0-9-]+$')
    empresa_id: int = Field(gt=0)
    entrega: EntregaGre
    destino_tipo: Literal['PROYECTO', 'ALMACEN', 'TERCERO']
    destino_almacen_id: int | None = Field(default=None, gt=0)
    tercero: TerceroDatos | None = None
    motivo: Literal['01', '04', '13']
    descripcion_motivo: str | None = Field(default=None, max_length=100)
    modalidad: Literal['01', '02']
    vehiculo_id: int | None = Field(default=None, gt=0)
    conductor_id: int | None = Field(default=None, gt=0)
    transportista: TransportistaDatos | None = None
    fecha_inicio_traslado: date
    peso_bruto: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    unidad_peso: Literal['KGM', 'TNE'] = 'KGM'

    @model_validator(mode='after')
    def coherencia(self):
        if self.destino_tipo == 'PROYECTO' and self.entrega.proyecto_id is None:
            raise ValueError('Selecciona el proyecto de destino.')
        if self.destino_tipo == 'ALMACEN' and (self.destino_almacen_id is None or self.entrega.proyecto_id is not None):
            raise ValueError('Selecciona el almacén receptor; un traslado entre almacenes no se imputa a un proyecto.')
        if (self.destino_tipo == 'TERCERO') != (self.tercero is not None):
            raise ValueError('Los datos del destinatario externo solo aplican a entregas a terceros.')
        if self.modalidad == '02' and (self.vehiculo_id is None or self.transportista is not None):
            raise ValueError('En transporte privado selecciona el vehículo (sin transportista externo).')
        if self.modalidad == '01' and (self.transportista is None or self.vehiculo_id is not None or self.conductor_id is not None):
            raise ValueError('En transporte público indica RUC y razón social del transportista.')
        if self.motivo == '13' and not (self.descripcion_motivo or '').strip():
            raise ValueError('Describe el motivo cuando eliges «Otros».')
        return self
