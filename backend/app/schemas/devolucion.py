from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class DevolucionDetalleCrear(BaseModel):
    producto_id: int

    cantidad: Decimal = Field(
        gt=0,
        decimal_places=4,
    )


class DevolucionCrear(BaseModel):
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

    detalles: list[DevolucionDetalleCrear] = Field(
        min_length=1,
    )


class DevolucionDetalleRespuesta(BaseModel):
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


class DevolucionRespuesta(BaseModel):
    movimiento_id: int

    fecha: date
    tipo: str

    proyecto_id: int

    tipo_documento: str
    numero_documento: str

    total_productos: int

    cantidad_total: Decimal
    costo_total: Decimal

    detalles: list[DevolucionDetalleRespuesta]