from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class EntregaDetalleCrear(BaseModel):
    producto_id: int

    cantidad: Decimal = Field(
        gt=0,
        decimal_places=2,
    )


class EntregaCrear(BaseModel):
    fecha: date

    proyecto_id: int

    tipo_documento: str = Field(
        min_length=1,
        max_length=30,
    )

    numero_documento: str = Field(
        min_length=1,
        max_length=60,
    )

    observacion: str | None = None

    detalles: list[EntregaDetalleCrear] = Field(
        min_length=1,
    )


class EntregaFIFORespuesta(BaseModel):
    lote_id: int
    lote_legacy_id: str | None

    fecha_entrada: date
    tipo_entrada: str

    cantidad_consumida: Decimal

    costo_unitario_real: Decimal
    costo_total_real: Decimal


class EntregaDetalleRespuesta(BaseModel):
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

    fifo: list[EntregaFIFORespuesta]


class EntregaRespuesta(BaseModel):
    movimiento_id: int

    fecha: date
    tipo: str

    proyecto_id: int

    tipo_documento: str
    numero_documento: str

    total_productos: int

    cantidad_total: Decimal
    costo_total: Decimal

    detalles: list[EntregaDetalleRespuesta]


class EntregaAnular(BaseModel):
    motivo: str = Field(
        min_length=5,
        max_length=500,
    )


class EntregaAnulacionRespuesta(BaseModel):
    movimiento_id: int
    numero_documento: str | None

    estado: str
    motivo: str

    total_productos: int

    cantidad_reintegrada: Decimal
    costo_total: Decimal
