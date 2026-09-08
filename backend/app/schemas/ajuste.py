from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class AjusteDetalleCrear(BaseModel):
    producto_id: int

    cantidad: Decimal = Field(
        gt=0,
        decimal_places=4,
    )


class AjustePositivoCrear(BaseModel):
    fecha: date

    motivo: str = Field(
        min_length=3,
        max_length=500,
    )

    observacion: str | None = Field(
        default=None,
        max_length=1000,
    )

    numero_documento: str = Field(
        min_length=1,
        max_length=60,
    )

    detalles: list[AjusteDetalleCrear] = Field(
        min_length=1,
    )


class AjustePositivoDetalleRespuesta(BaseModel):
    detalle_id: int
    lote_id: int

    producto_id: int

    codigo: str
    descripcion: str
    unidad: str

    cantidad: Decimal

    costo_unitario: Decimal
    costo_total: Decimal

    metodo_valorizacion: str

    stock_anterior: Decimal
    stock_nuevo: Decimal


class AjustePositivoRespuesta(BaseModel):
    movimiento_id: int

    fecha: date
    tipo: str

    tipo_documento: str
    numero_documento: str

    motivo: str

    total_productos: int

    cantidad_total: Decimal
    costo_total: Decimal

    detalles: list[AjustePositivoDetalleRespuesta]

class AjusteFIFORespuesta(BaseModel):
    lote_id: int
    lote_legacy_id: str | None

    fecha_entrada: date
    tipo_entrada: str

    cantidad_consumida: Decimal

    costo_unitario_real: Decimal
    costo_total_real: Decimal


class AjusteNegativoCrear(BaseModel):
    fecha: date

    motivo: str = Field(
        min_length=3,
        max_length=500,
    )

    observacion: str | None = Field(
        default=None,
        max_length=1000,
    )

    numero_documento: str = Field(
        min_length=1,
        max_length=60,
    )

    detalles: list[AjusteDetalleCrear] = Field(
        min_length=1,
    )


class AjusteNegativoDetalleRespuesta(BaseModel):
    detalle_id: int

    producto_id: int
    codigo: str
    descripcion: str
    unidad: str

    cantidad: Decimal

    costo_unitario_promedio: Decimal
    costo_total: Decimal

    stock_anterior: Decimal
    stock_nuevo: Decimal

    lotes_consumidos: int

    fifo: list[AjusteFIFORespuesta]


class AjusteNegativoRespuesta(BaseModel):
    movimiento_id: int

    fecha: date
    tipo: str

    tipo_documento: str
    numero_documento: str

    motivo: str

    total_productos: int

    cantidad_total: Decimal
    costo_total: Decimal

    detalles: list[AjusteNegativoDetalleRespuesta]