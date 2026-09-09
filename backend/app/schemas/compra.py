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

    # Inventario destino.
    #
    # ALMACEN:
    #   ALM-001
    #
    # HSE:
    #   HSE-EPP
    #   HSE-BOT
    #   HSE-KIT
    #
    # Se mantiene ALM-001 como valor por defecto para
    # conservar compatibilidad con las compras actuales.
    almacen_codigo: str = Field(
        default="ALM-001",
        min_length=1,
        max_length=20,
    )

    tipo_documento: str = Field(
        min_length=1,
        max_length=30,
    )

    numero_documento: str = Field(
        min_length=1,
        max_length=60,
    )

    # Si aun no se dispone de la factura escaneada,
    # puede indicarse el motivo.
    motivo_factura_pendiente: str | None = None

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

    almacen_id: int
    almacen_codigo: str

    tipo_documento: str
    numero_documento: str

    expediente_compra_id: int
    estado_documental: str

    total_productos: int
    cantidad_total: Decimal
    costo_total: Decimal

    detalles: list[CompraDetalleRespuesta]