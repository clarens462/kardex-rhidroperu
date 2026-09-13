from datetime import datetime

from pydantic import (
    BaseModel,
    Field,
    field_validator,
)


class ProyectoCrear(BaseModel):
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


class ProyectoNombreActualizar(BaseModel):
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


class ProyectoRespuesta(BaseModel):
    id: int
    nombre: str
    estado: str
    creado_en: datetime
    actualizado_en: datetime

    model_config = {
        "from_attributes": True
    }
