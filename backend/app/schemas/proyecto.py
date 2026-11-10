from datetime import datetime
from typing import Literal

from pydantic import (
    BaseModel,
    Field,
    field_validator,
)

from app.schemas.ubicacion import UbicacionDatos, UbicacionRespuesta


TipoProyecto = Literal['PROYECTO', 'TORRE', 'FRENTE', 'ETAPA']


class ProyectoCrear(UbicacionDatos):
    tipo: TipoProyecto = 'PROYECTO'
    padre_id: int | None = Field(default=None, gt=0)
    empresa_id: int | None = Field(default=None, gt=0)
    nombre: str = Field(
        min_length=2,
        max_length=200,
    )

    @field_validator("nombre")
    @classmethod
    def normalizar_nombre(
        cls,
        valor: str,
    ) -> str:
        valor = " ".join(
            valor.strip().split()
        )

        if not valor:
            raise ValueError(
                "El nombre del proyecto es obligatorio."
            )

        return valor


class ProyectoNombreActualizar(UbicacionDatos):
    tipo: TipoProyecto | None = None
    padre_id: int | None = Field(default=None, gt=0)
    empresa_id: int | None = Field(default=None, gt=0)
    nombre: str = Field(
        min_length=2,
        max_length=200,
    )

    @field_validator("nombre")
    @classmethod
    def normalizar_nombre(
        cls,
        valor: str,
    ) -> str:
        valor = " ".join(
            valor.strip().split()
        )

        if not valor:
            raise ValueError(
                "El nombre del proyecto es obligatorio."
            )

        return valor


class ProyectoEstadoActualizar(BaseModel):
    activo: bool


class ProyectoAsignacionActualizar(BaseModel):
    activo: bool


class ProyectoRespuesta(UbicacionRespuesta):
    tipo: TipoProyecto = 'PROYECTO'
    padre_id: int | None = None
    empresa_id: int | None = None
    codigo_establecimiento_sunat: str | None = None  # UAT-005: only when the location is a registered SUNAT establishment
    clasificacion_ubicacion: str | None = None  # UAT-008: ESTABLECIMIENTO_PROPIO | OBRA_CLIENTE | PUNTO_OPERATIVO | OTRO; None = not classified
    punto_recepcion: str | None = None  # UAT-008: internal reception point (tower, front, site store...)
    id: int
    nombre: str
    estado: str
    creado_en: datetime
    actualizado_en: datetime

    model_config = {
        "from_attributes": True
    }
