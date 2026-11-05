"""Atomic company form; the historical EmpresaDatos contract stays unchanged."""
from datetime import datetime
from pydantic import ConfigDict, Field, field_validator, model_validator
from app.schemas.empresa_gestionada import EmpresaDatos
from app.services.gre_catalogos import ruc_valido


class EmpresaRucGuardar(EmpresaDatos):
    model_config = ConfigDict(extra='forbid')
    empresa_id: int | None = Field(default=None, gt=0)
    ruc: str | None = Field(pattern=r'^[0-9]{11}$')
    razon_social: str | None = Field(default=None, max_length=250)
    domicilio_fiscal: str | None = Field(default=None, max_length=300)
    direccion_documentos: str | None = Field(default=None, max_length=300)
    esperado_actualizado_en: datetime | None = None

    @field_validator('ruc')
    @classmethod
    def validar_ruc(cls, value):
        if value is not None and not ruc_valido(value):
            raise ValueError('RUC inválido: revisa formato y dígito verificador.')
        return value

    @model_validator(mode='after')
    def version_obligatoria(self):
        if self.empresa_id is not None and (self.esperado_actualizado_en is None
                or self.esperado_actualizado_en.utcoffset() is None):
            raise ValueError('Recarga la empresa antes de editar: falta la versión vigente.')
        if self.empresa_id is None and self.esperado_actualizado_en is not None:
            raise ValueError('Una empresa nueva no tiene versión anterior.')
        return self
