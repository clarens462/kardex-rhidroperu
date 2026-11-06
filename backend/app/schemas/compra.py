from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.schemas.proveedor_oferta import OfertaProveedorDatos


class CompraProveedorCatalogoItem(OfertaProveedorDatos):
    id: int
    razon_social: str


class CompraProveedorCrear(OfertaProveedorDatos):
    razon_social: str = Field(
        min_length=2,
        max_length=200,
    )

    ruc: str | None = Field(
        default=None,
        min_length=11,
        max_length=11,
        pattern=r"^\d{11}$",
    )


class CompraProductoCatalogoItem(BaseModel):
    id: int
    codigo: str
    descripcion: str
    marca: str | None
    unidad: str


class CatalogoProductosPagina(BaseModel):
    items: list[CompraProductoCatalogoItem]
    total: int
    pagina: int
    limite: int


class CompraProductoCrear(BaseModel):
    model_config = ConfigDict(extra='forbid')

    codigo: str = Field(
        min_length=1,
        max_length=50,
    )

    descripcion: str = Field(
        min_length=2,
        max_length=300,
    )

    marca: str | None = Field(
        default=None,
        max_length=100,
    )

    unidad: str = Field(
        min_length=1,
        max_length=30,
    )


class CompraAlmacenCatalogoItem(BaseModel):
    id: int
    codigo: str
    nombre: str


class CompraDetalleCrear(BaseModel):
    producto_id: int

    cantidad: Decimal = Field(
        gt=0,
        decimal_places=2,
    )

    costo_unitario: Decimal = Field(
        ge=0,
        decimal_places=6,
    )


class CompraCrear(BaseModel):
    fecha: date

    proveedor_id: int

    almacen_codigo: str | None = Field(
        default=None,
        min_length=1,
        max_length=20,
    )

    # Si es True, la compra puede registrarse
    # aun cuando el proveedor todavia no haya
    # entregado factura, boleta u otro documento.
    documento_pendiente: bool = False

    tipo_documento: str | None = Field(
        default=None,
        max_length=30,
    )

    numero_documento: str | None = Field(
        default=None,
        max_length=60,
    )

    motivo_factura_pendiente: str | None = None

    observacion: str | None = None

    detalles: list[CompraDetalleCrear] = Field(
        min_length=1,
    )



class RecepcionPagoCantidad(BaseModel):
    pago_detalle_id: int = Field(gt=0)
    cantidad: Decimal = Field(gt=0, max_digits=18, decimal_places=4)


class CompraDesdePagoCrear(BaseModel):
    fecha: date

    documento_pendiente: bool = False
    detalles: list[RecepcionPagoCantidad] | None = Field(default=None, min_length=1)
    clave_idempotencia: UUID | None = None

    @model_validator(mode='after')
    def validar_recepcion_parcial(self):
        if (self.detalles is None) != (self.clave_idempotencia is None):
            raise ValueError('Las cantidades aceptadas y la clave de recepción deben enviarse juntas.')
        if self.detalles and len({item.pago_detalle_id for item in self.detalles}) != len(self.detalles):
            raise ValueError('Un detalle de pago no puede repetirse en la recepción.')
        return self

    tipo_documento: str | None = Field(
        default=None,
        max_length=30,
    )

    numero_documento: str | None = Field(
        default=None,
        max_length=60,
    )

    motivo_factura_pendiente: str | None = None

    observacion: str | None = None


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

    almacen_id: int
    almacen_codigo: str

    documento_pendiente: bool

    tipo_documento: str | None
    numero_documento: str | None

    expediente_compra_id: int
    estado_documental: str

    total_productos: int
    cantidad_total: Decimal
    costo_total: Decimal

    detalles: list[CompraDetalleRespuesta]


class CompraHistorialItem(BaseModel):
    id: int

    fecha: date

    proveedor_id: int | None
    proveedor: str | None

    tipo_documento: str | None
    numero_documento: str | None

    estado: str

    total_productos: int
    cantidad_total: Decimal
    costo_total: Decimal


class CompraHistorialLinea(BaseModel):
    id: int
    codigo: str
    descripcion: str
    unidad: str
    cantidad: Decimal
    costo_unitario: Decimal | None
    subtotal: Decimal | None


class CompraHistorialDetalle(BaseModel):
    id: int
    fecha: date
    proveedor: str | None
    tipo_documento: str | None
    numero_documento: str | None
    estado: str
    almacen_codigo: str
    almacen: str
    observacion: str | None
    costo_total: Decimal
    detalles: list[CompraHistorialLinea]


class CompraHistorialListado(BaseModel):
    estados_disponibles: list[str] = Field(default_factory=list)
    proveedores_disponibles: list[CompraProveedorCatalogoItem] = Field(default_factory=list)

    total: int

    pagina: int
    limite: int
    total_paginas: int

    items: list[CompraHistorialItem]

