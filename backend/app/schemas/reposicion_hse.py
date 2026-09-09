from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class ReposicionHSECrear(BaseModel):
    inspeccion_detalle_id: int = Field(
        ge=1,
    )

    fecha: date

    # Permite reposicion parcial.
    # Si no se envia, repone todo
    # el saldo pendiente.
    cantidad: Decimal | None = Field(
        default=None,
        gt=0,
        decimal_places=4,
    )

    observacion: str | None = None


class ReposicionHSEFIFORespuesta(BaseModel):
    lote_id: int

    fecha_entrada: date
    tipo_entrada: str

    cantidad_consumida: Decimal

    costo_unitario: Decimal
    costo_total: Decimal


class EstadoReposicionHSERespuesta(BaseModel):
    inspeccion_detalle_id: int

    inspeccion_id: int

    activo_hse_id: int
    activo_codigo: str
    activo_tipo: str

    producto_id: int
    producto_codigo: str
    producto_descripcion: str
    unidad: str | None

    cantidad_requerida_reponer: Decimal
    cantidad_repuesta_acumulada: Decimal
    cantidad_pendiente: Decimal

    completa: bool


class ReposicionHSERespuesta(BaseModel):
    reposicion_id: int

    inspeccion_detalle_id: int
    inspeccion_id: int

    activo_hse_id: int
    activo_codigo: str
    activo_tipo: str

    almacen_id: int
    almacen_codigo: str

    producto_id: int
    producto_codigo: str
    producto_descripcion: str
    unidad: str

    cantidad_requerida_reponer: Decimal

    cantidad_repuesta_anterior: Decimal
    cantidad_repuesta: Decimal
    cantidad_repuesta_acumulada: Decimal
    cantidad_pendiente: Decimal

    completa: bool

    movimiento_id: int
    movimiento_detalle_id: int
    numero_documento: str

    stock_anterior: Decimal
    stock_nuevo: Decimal

    costo_unitario_promedio: Decimal
    costo_total: Decimal

    fifo: list[
        ReposicionHSEFIFORespuesta
    ]