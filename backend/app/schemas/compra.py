from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class CompraDetalleCrear(BaseModel):
    producto_id: int

    cantidad: Decimal = Field(
        gt=0,
        decimal_places=4,
    )

    costo_unitario: Decimal = Field(
        ge=0,
        decimal_places=6,
    )


class CompraCrear(BaseModel):
    fecha: date

    proveedor_id: int

    tipo_documento: str = Field(
        min_length=1,
        max_length=30,
    )

    numero_documento: str = Field(
        min_length=1,
        max_length=60,
    )

    observacion: str | None = None

    detalles: list[CompraDetalleCrear] = Field(
        min_length=1,
    )


class CompraDetalleRespuesta(BaseModel):
    detalle_id: int
    lote_id: int

    producto_id: int
    codigo: str
    descripcion: str
    unidad: str

    cantidad: Decimal
    costo_unitario: Decimal
    costo_total: Decimal

    stock_anterior: Decimal
    stock_nuevo: Decimal


class CompraRespuesta(BaseModel):
    movimiento_id: int
    fecha: date

    tipo: str
    proveedor_id: int

    tipo_documento: str
    numero_documento: str

    total_productos: int
    cantidad_total: Decimal
    costo_total: Decimal

    detalles: list[CompraDetalleRespuesta]