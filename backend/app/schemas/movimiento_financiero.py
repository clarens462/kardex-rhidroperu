from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class MovimientoFinancieroCrear(BaseModel):
    tipo: Literal["INGRESO", "SALIDA"]
    fecha: date

    categoria: str = Field(
        min_length=1,
        max_length=100,
    )

    descripcion: str = Field(
        min_length=1,
        max_length=2000,
    )

    tipo_tercero: Literal[
        "CLIENTE",
        "PROVEEDOR",
        "BENEFICIARIO",
        "OTRO",
    ]

    tercero_nombre: str = Field(
        min_length=1,
        max_length=200,
    )

    proveedor_id: int | None = None

    medio_pago: str = Field(
        min_length=1,
        max_length=50,
    )

    numero_documento: str | None = Field(
        default=None,
        max_length=100,
    )

    numero_operacion: str | None = Field(
        default=None,
        max_length=100,
    )

    moneda: Literal["PEN", "USD"] = "PEN"

    monto: Decimal = Field(
        gt=0,
        decimal_places=2,
    )

    observacion: str | None = Field(
        default=None,
        max_length=2000,
    )


class MovimientoFinancieroArchivoRespuesta(BaseModel):
    id: int
    movimiento_financiero_id: int
    nombre_original: str
    mime_type: str
    tamano_bytes: int
    version: int
    activo: bool
    usuario_subida_id: int | None
    fecha_subida: datetime
    observacion: str | None


class MovimientoFinancieroRespuesta(BaseModel):
    id: int
    tipo: str
    fecha: date
    categoria: str
    descripcion: str
    tipo_tercero: str
    tercero_nombre: str
    proveedor_id: int | None
    medio_pago: str
    numero_documento: str | None
    numero_operacion: str | None
    moneda: str
    monto: Decimal
    observacion: str | None
    cotizacion_id: int | None
    orden_compra_id: int | None
    compra_movimiento_id: int | None
    estado: str
    usuario_registro_id: int | None
    usuario_registro: str | None
    creado_en: datetime
    actualizado_en: datetime
    evidencia_actual: MovimientoFinancieroArchivoRespuesta | None


class MovimientosFinancierosListadoRespuesta(BaseModel):
    total: int
    items: list[MovimientoFinancieroRespuesta]


class SaldoMonedaRespuesta(BaseModel):
    moneda: str
    ingresos: Decimal
    salidas: Decimal
    saldo: Decimal


class SaldosFinancierosRespuesta(BaseModel):
    items: list[SaldoMonedaRespuesta]


class PagoCotizacionDetalleCrear(BaseModel):
    cotizacion_detalle_id: int

    cantidad: Decimal = Field(
        gt=0,
        decimal_places=4,
    )


class PagoCotizacionDetalleRespuesta(BaseModel):
    id: int
    cotizacion_detalle_id: int
    producto_id: int
    cantidad_cotizada: Decimal
    cantidad_pagada: Decimal
    precio_unitario: Decimal
    subtotal_pagado: Decimal


class PagoCotizacionRespuesta(BaseModel):
    movimiento: MovimientoFinancieroRespuesta
    requerimiento_id: int
    requerimiento_codigo: str
    estado_requerimiento: str
    cotizacion_id: int
    estado_cotizacion: str
    importe_cotizado: Decimal
    importe_pagado: Decimal
    detalles_pagados: list[PagoCotizacionDetalleRespuesta]



# BLOQUE_36C2_PAGOS_OC

class PagoOrdenCompraDetalleCrear(BaseModel):
    cotizacion_detalle_id: int

    cantidad: Decimal = Field(
        gt=0,
        decimal_places=4,
    )


class PagoOrdenCompraDetalleRespuesta(BaseModel):
    cotizacion_detalle_id: int
    producto_id: int

    cantidad_orden: Decimal
    cantidad_pagada_este_pago: Decimal
    cantidad_pagada_acumulada: Decimal
    cantidad_pendiente: Decimal

    precio_unitario: Decimal
    subtotal_base_pago: Decimal


class PagoOrdenCompraRespuesta(BaseModel):
    movimiento: MovimientoFinancieroRespuesta

    orden_compra_id: int
    orden_compra_codigo: str
    orden_compra_version: int

    moneda: str

    total_oc: Decimal
    importe_pago: Decimal
    importe_pagado_acumulado: Decimal
    saldo_pendiente: Decimal

    estado_pago: Literal[
        "SIN_PAGO",
        "PAGO_PARCIAL",
        "PAGADA",
    ]

    detalles_pagados: list[
        PagoOrdenCompraDetalleRespuesta
    ]


class RecepcionPagoDetalle(BaseModel):
    id: int
    cotizacion_detalle_id: int
    producto_id: int
    cantidad: Decimal
    cantidad_recibida: Decimal
    cantidad_reservada: Decimal
    cantidad_pendiente: Decimal


class RecepcionPagoHistorialDetalle(BaseModel):
    pago_detalle_id: int
    producto_id: int
    cotizacion_detalle_id: int
    cantidad: Decimal


class RecepcionPagoHistorial(BaseModel):
    id: str
    fecha: date
    estado: str
    movimiento_id: int | None
    pendiente_id: int | None
    observacion: str | None
    numero_documento: str | None = None
    detalles: list[RecepcionPagoHistorialDetalle]


class PagoOrdenCompraResumenItem(MovimientoFinancieroRespuesta):
    detalles_pagados: list[RecepcionPagoDetalle]
    recepciones: list[RecepcionPagoHistorial]
    recepcion_completa: bool
    recepcion_habilitada: bool


class PagosOrdenCompraResumenRespuesta(BaseModel):
    recepcion_permitida: bool = False
    orden_compra_id: int
    orden_compra_codigo: str
    orden_compra_version: int

    moneda: str

    total_oc: Decimal
    importe_pagado: Decimal
    saldo_pendiente: Decimal

    estado_pago: Literal[
        "SIN_PAGO",
        "PAGO_PARCIAL",
        "PAGADA",
    ]

    cantidad_pagos: int
    pagos: list[PagoOrdenCompraResumenItem]
