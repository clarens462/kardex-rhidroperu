from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Self

from pydantic import (
    BaseModel,
    Field,
    model_validator,
)


class RevisionDocumentalCrear(BaseModel):
    estado: Literal[
        "VERIFICADA",
        "OBSERVADA",
    ]

    observacion: str | None = Field(
        default=None,
        max_length=2000,
    )

    @model_validator(mode="after")
    def validar_observacion(self) -> Self:
        if self.estado == "OBSERVADA":
            if (
                not self.observacion
                or not self.observacion.strip()
            ):
                raise ValueError(
                    "Una documentacion observada "
                    "requiere una observacion."
                )

        return self


class RevisionDocumentalRespuesta(BaseModel):
    movimiento_id: int
    expediente_compra_id: int

    estado_documental: str

    observacion_contabilidad: str | None

    usuario_revision_id: int | None
    fecha_revision: datetime | None


class CompraDocumentalResumen(BaseModel):
    movimiento_id: int
    expediente_compra_id: int

    fecha: date

    area: str
    almacen_codigo: str

    proveedor_id: int | None
    proveedor: str | None

    tipo_documento: str | None
    numero_documento: str | None

    estado_documental: str

    motivo_pendiente: str | None
    observacion_contabilidad: str | None

    costo_total: Decimal

    antiguedad_dias: int
    prioridad: str

    tiene_comprobante_principal: bool

    comprobante_tipo: str | None
    comprobante_version: int | None
    fecha_subida_comprobante: datetime | None


class ControlDocumentarioRespuesta(BaseModel):
    total_registros: int
    monto_total: Decimal

    items: list[CompraDocumentalResumen]