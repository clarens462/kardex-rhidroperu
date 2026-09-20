from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


class MovimientoResumen(BaseModel):
    id: int
    detalle_id: int

    fecha: date
    tipo: str

    almacen_codigo: str
    almacen_nombre: str

    proyecto: str | None
    proveedor: str | None

    tipo_documento: str | None
    numero_documento: str | None

    motivo: str | None

    usuario_id: int | None
    usuario: str | None
    usuario_nombre: str | None
    usuario_rol: str | None

    estado: str
    origen: str

    producto_id: int
    codigo: str
    descripcion: str
    marca: str | None
    unidad: str

    cantidad: Decimal
    costo_unitario: Decimal | None
    costo_total: Decimal | None
    metodo_valorizacion: str | None

    # Compatibilidad con el contrato anterior.
    productos: int
    cantidad_total: Decimal


class MovimientoListado(BaseModel):
    total: int
    pagina: int
    limite: int
    total_paginas: int

    items: list[MovimientoResumen]


class FIFOAsignacion(BaseModel):
    consumo_id: int
    legacy_id: str | None

    lote_id: int
    lote_legacy_id: str | None

    fecha_entrada: date
    tipo_entrada: str

    documento_lote: str | None

    cantidad_consumida: Decimal

    costo_unitario_real: Decimal
    costo_total_real: Decimal

    metodo: str


class LoteGenerado(BaseModel):
    lote_id: int
    legacy_id: str | None

    fecha_entrada: date
    tipo_entrada: str

    documento_legacy: str | None
    referencia_legacy: str | None

    cantidad_inicial: Decimal
    cantidad_disponible: Decimal

    costo_unitario: Decimal


class MovimientoDetalleItem(BaseModel):
    id: int
    legacy_id: str | None

    producto_id: int
    codigo: str

    descripcion: str
    marca: str | None
    unidad: str

    cantidad: Decimal

    costo_unitario: Decimal | None
    costo_total: Decimal | None

    metodo_valorizacion: str | None

    cantidad_fifo: Decimal
    costo_fifo_total: Decimal

    fifo: list[FIFOAsignacion]

    lotes_generados: list[LoteGenerado]


class MovimientoCompleto(BaseModel):
    id: int
    fecha: date
    tipo: str

    proyecto: str | None
    proveedor: str | None

    tipo_documento: str | None
    numero_documento: str | None

    motivo: str | None
    observacion: str | None

    # Usuario nuevo de la aplicación
    usuario_id: int | None
    usuario: str | None
    usuario_nombre: str | None
    usuario_rol: str | None

    estado: str
    origen: str

    # Usuario histórico proveniente del Excel
    usuario_legacy: str | None
    fecha_registro_legacy: datetime | None

    productos: int

    cantidad_total: Decimal
    costo_total: Decimal

    detalles: list[MovimientoDetalleItem]


class MovimientoProveedorCatalogo(BaseModel):
    id: int
    razon_social: str
    estado: str
