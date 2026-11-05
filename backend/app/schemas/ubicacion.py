"""Shared optional physical location: address + INEI ubigeo chosen from the catalogue (never typed free-form)."""
from pydantic import BaseModel, Field, computed_field, field_validator, model_validator

from app.services import ubigeo as catalogo

CAMPOS_UBICACION = ('direccion', 'ubigeo')


class UbicacionDatos(BaseModel):
    direccion: str | None = Field(default=None, max_length=250)
    ubigeo: str | None = Field(default=None, min_length=6, max_length=6)

    @field_validator('direccion', 'ubigeo', mode='before')
    @classmethod
    def limpiar_ubicacion(cls, value):
        if not isinstance(value, str):
            return value
        if any(ord(c) < 32 for c in value):
            raise ValueError('No se permiten caracteres de control.')
        value = ' '.join(value.split())
        return value or None

    @model_validator(mode='after')
    def ubicacion_consistente(self):
        if self.ubigeo is not None and not catalogo.existe(self.ubigeo):
            raise ValueError('Selecciona un distrito válido del catálogo.')
        if (self.direccion is None) != (self.ubigeo is None):
            raise ValueError('Completa la dirección y el distrito, o deja ambos vacíos.')
        return self


class UbicacionRespuesta(BaseModel):
    direccion: str | None = None
    ubigeo: str | None = None

    @computed_field
    @property
    def ubicacion(self) -> dict | None:
        return catalogo.describir(self.ubigeo)
