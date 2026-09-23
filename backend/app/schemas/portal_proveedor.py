from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel

from app.schemas.orden_compra import (
    OrdenCompraDatosPdf,
    OrdenCompraDetalleRespuesta,
)


class OrdenCompraProveedorListadoItem(BaseModel):
    id: int
    codigo: str
    version: int
    fecha_emision: date
    moneda: str
    proyecto: str | None
    total: Decimal
    estado: str
    enviado_proveedor_en: datetime | None
    visto_proveedor_en: datetime | None


class OrdenCompraProveedorListadoRespuesta(BaseModel):
    total: int
    items: list[OrdenCompraProveedorListadoItem]


class OrdenCompraProveedorRespuesta(BaseModel):
    id: int
    codigo: str
    version: int
    fecha_emision: date
    moneda: str

    proveedor: str
    proveedor_ruc: str | None
    cotizacion_numero: str | None
    proyecto: str | None

    subtotal: Decimal
    igv_porcentaje: Decimal
    igv_monto: Decimal
    total: Decimal

    estado: str

    datos_pdf: OrdenCompraDatosPdf

    condiciones_generales: str | None
    condiciones_pago: str | None
    plazo_entrega: str | None
    garantia: str | None
    lugar_entrega: str | None
    observacion: str | None

    enviado_proveedor_en: datetime | None
    visto_proveedor_en: datetime | None

    detalles: list[OrdenCompraDetalleRespuesta]


class OrdenCompraProveedorVistaRespuesta(BaseModel):
    orden_compra_id: int
    codigo: str
    estado_anterior: str
    estado_nuevo: str
    visto_proveedor_en: datetime
