from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator


class CotizacionDetalleCrear(BaseModel):
    requerimiento_detalle_id: int
    cantidad: Decimal = Field(gt=0, decimal_places=4)
    precio_unitario: Decimal = Field(ge=0, decimal_places=6)


class CotizacionCrear(BaseModel):
    proveedor_id: int
    numero: str | None = Field(default=None, max_length=80)
    fecha: date
    moneda: str = Field(default="PEN", min_length=3, max_length=3)
    prioridad: Literal["NORMAL", "IMPORTANTE", "URGENTE"] = "NORMAL"
    motivo_prioridad: str | None = Field(default=None, max_length=2000)
    observacion: str | None = Field(default=None, max_length=2000)
    detalles: list[CotizacionDetalleCrear] = Field(min_length=1)

    @model_validator(mode="after")
    def validar_prioridad(self) -> Self:
        if self.prioridad in {"IMPORTANTE", "URGENTE"}:
            if not self.motivo_prioridad or not self.motivo_prioridad.strip():
                raise ValueError(
                    "Debe indicar el motivo cuando la cotizacion "
                    "es IMPORTANTE o URGENTE."
                )
        return self


class CotizacionesEnviarRevisionCrear(BaseModel):
    comentario: str | None = Field(default=None, max_length=2000)


class CotizacionDetalleRespuesta(BaseModel):
    id: int
    requerimiento_detalle_id: int
    producto_id: int
    producto_codigo: str
    descripcion: str
    unidad: str
    cantidad_requerida: Decimal
    cantidad_cotizada: Decimal
    precio_unitario: Decimal
    subtotal: Decimal


class CotizacionArchivoRespuesta(BaseModel):
    id: int
    cotizacion_id: int
    nombre_original: str
    mime_type: str
    tamano_bytes: int
    version: int
    activo: bool
    usuario_subida_id: int | None
    fecha_subida: datetime
    observacion: str | None


class CotizacionRespuesta(BaseModel):
    id: int
    requerimiento_id: int
    requerimiento_codigo: str
    proveedor_id: int
    proveedor: str
    numero: str | None
    fecha: date
    moneda: str
    importe_total: Decimal
    prioridad: str
    motivo_prioridad: str | None
    estado: str
    usuario_cotizador_id: int | None
    usuario_cotizador: str | None
    observacion: str | None
    creado_en: datetime
    actualizado_en: datetime
    detalles: list[CotizacionDetalleRespuesta]
    archivo_actual: CotizacionArchivoRespuesta | None


class CotizacionesListadoRespuesta(BaseModel):
    total: int
    items: list[CotizacionRespuesta]


class CotizacionesRevisionRespuesta(BaseModel):
    requerimiento_id: int
    requerimiento_codigo: str
    estado_requerimiento: str
    cotizaciones_enviadas: int


class CotizacionAprobarPagoCrear(BaseModel):
    comentario: str | None = Field(
        default=None,
        max_length=2000,
    )


class CotizacionAprobarPagoRespuesta(BaseModel):
    requerimiento_id: int
    requerimiento_codigo: str
    estado_requerimiento: str
    cotizacion_id: int
    estado_cotizacion: str
    cotizaciones_descartadas: int
