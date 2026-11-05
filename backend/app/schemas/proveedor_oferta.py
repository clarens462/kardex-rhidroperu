"""Declared offerings, independent from registered products and inventory."""
from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator

CategoriaOferta = Literal['EPP','HERRAMIENTAS','REPUESTOS','ELECTRICOS','CONSTRUCCION','MANTENIMIENTO','TRANSPORTE','OTROS']
CATEGORIAS_OFERTA = {
    'EPP': 'Equipos de protección personal (EPP)', 'HERRAMIENTAS': 'Herramientas',
    'REPUESTOS': 'Repuestos mecánicos', 'ELECTRICOS': 'Materiales eléctricos',
    'CONSTRUCCION': 'Materiales de construcción', 'MANTENIMIENTO': 'Servicios de mantenimiento',
    'TRANSPORTE': 'Transporte y logística', 'OTROS': 'Otros',
}


class OfertaProveedorDatos(BaseModel):
    categorias_oferta: list[CategoriaOferta] = Field(default_factory=list, max_length=8)
    detalle_oferta: str | None = Field(default=None, max_length=1500)

    @field_validator('categorias_oferta')
    @classmethod
    def sin_duplicados(cls, value):
        return list(dict.fromkeys(value))

    @field_validator('detalle_oferta')
    @classmethod
    def detalle_limpio(cls, value):
        return value.strip() or None if value is not None else None

    @model_validator(mode='after')
    def otros_explicado(self):
        if 'OTROS' in self.categorias_oferta and not self.detalle_oferta:
            raise ValueError('Especifica los productos o servicios al seleccionar Otros.')
        return self
