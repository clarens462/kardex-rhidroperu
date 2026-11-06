from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class OrdenCompraDatosPdf(BaseModel):
    proveedor_direccion: str | None = Field(
        default=None,
        max_length=500,
    )
    proveedor_distrito: str | None = Field(
        default=None,
        max_length=150,
    )
    contacto_proveedor_nombre: str | None = Field(
        default=None,
        max_length=200,
    )
    contacto_proveedor_telefono: str | None = Field(
        default=None,
        max_length=60,
    )
    contacto_proveedor_email: str | None = Field(
        default=None,
        max_length=200,
    )

    representante_1_nombre: str | None = Field(
        default=None,
        max_length=200,
    )
    representante_1_email: str | None = Field(
        default=None,
        max_length=200,
    )
    representante_1_cargo: str | None = Field(
        default=None,
        max_length=200,
    )
    representante_1_telefono: str | None = Field(
        default=None,
        max_length=60,
    )

    representante_2_nombre: str | None = Field(
        default=None,
        max_length=200,
    )
    representante_2_email: str | None = Field(
        default=None,
        max_length=200,
    )
    representante_2_cargo: str | None = Field(
        default=None,
        max_length=200,
    )
    representante_2_telefono: str | None = Field(
        default=None,
        max_length=60,
    )

    cta_contrato: str | None = Field(
        default=None,
        max_length=100,
    )
    gabinete: str | None = Field(
        default=None,
        max_length=100,
    )
    pig: str | None = Field(
        default=None,
        max_length=100,
    )

    cliente_nombre: str | None = Field(
        default=None,
        max_length=200,
    )
    cliente_documento: str | None = Field(
        default=None,
        max_length=30,
    )
    cliente_direccion: str | None = Field(
        default=None,
        max_length=500,
    )
    cliente_distrito: str | None = Field(
        default=None,
        max_length=150,
    )
    cliente_telefono: str | None = Field(
        default=None,
        max_length=60,
    )


class OrdenCompraDetalleCrear(BaseModel):
    cotizacion_detalle_id: int
    cantidad: Decimal = Field(
        gt=0,
        decimal_places=4,
    )
    descripcion: str | None = Field(
        default=None,
        max_length=5000,
    )


class OrdenCompraCrear(BaseModel):
    empresa_compradora_id: int = Field(gt=0)
    fecha_emision: date
    igv_porcentaje: Decimal = Field(
        default=Decimal("18.0000"),
        ge=0,
        le=100,
        decimal_places=4,
    )
    datos_pdf: OrdenCompraDatosPdf = Field(
        default_factory=OrdenCompraDatosPdf
    )
    condiciones_generales: str | None = Field(
        default=None,
        max_length=5000,
    )
    condiciones_pago: str | None = Field(
        default=None,
        max_length=3000,
    )
    plazo_entrega: str | None = Field(
        default=None,
        max_length=2000,
    )
    garantia: str | None = Field(
        default=None,
        max_length=2000,
    )
    lugar_entrega: str | None = Field(
        default=None,
        max_length=2000,
    )
    observacion: str | None = Field(
        default=None,
        max_length=5000,
    )
    detalles: list[OrdenCompraDetalleCrear] = Field(
        min_length=1,
    )


class OrdenCompraDetalleRespuesta(BaseModel):
    id: int
    cotizacion_detalle_id: int
    producto_id: int
    item_numero: int
    descripcion: str
    unidad: str
    cantidad_cotizada: Decimal
    cantidad_ordenada: Decimal
    precio_unitario: Decimal
    subtotal: Decimal


class EmpresaCompradoraSnapshot(BaseModel):
    id: int
    razon_social: str
    ruc: str
    domicilio_fiscal: str
    direccion_documentos: str


class EmpresaCompradoraOpcion(BaseModel):
    id: int
    nombre: str
    ruc: str | None
    completa: bool


class OrdenCompraRespuesta(BaseModel):
    empresa_compradora: EmpresaCompradoraSnapshot | None = None
    id: int
    codigo: str
    version: int
    es_actual: bool
    orden_origen_id: int | None = None

    requerimiento_id: int
    requerimiento_codigo: str
    cotizacion_id: int
    cotizacion_numero: str | None

    proveedor_id: int
    proveedor: str
    proveedor_ruc: str | None

    proyecto_id: int | None
    proyecto: str | None

    almacen_destino_id: int
    almacen_destino_codigo: str

    fecha_emision: date
    moneda: str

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

    respuesta_proveedor: (
        OrdenCompraRespuestaProveedorInterna
        | None
    ) = None

    creado_por_id: int | None
    creado_en: datetime
    actualizado_en: datetime

    detalles: list[OrdenCompraDetalleRespuesta]


class OrdenCompraListadoRespuesta(BaseModel):
    total: int
    items: list[OrdenCompraRespuesta]

class OrdenCompraAccionCrear(BaseModel):
    comentario: str | None = Field(
        default=None,
        max_length=3000,
    )


class OrdenCompraAccionRespuesta(BaseModel):
    orden_compra_id: int
    codigo: str
    version: int
    estado_anterior: str
    estado_nuevo: str
    comentario: str | None
    usuario_id: int
    fecha: datetime

class OrdenCompraVersionDetalleCrear(BaseModel):
    cotizacion_detalle_id: int

    cantidad: Decimal = Field(
        gt=0,
        decimal_places=4,
    )

    precio_unitario: Decimal | None = Field(
        default=None,
        ge=0,
        decimal_places=6,
    )

    descripcion: str | None = Field(
        default=None,
        max_length=5000,
    )


class OrdenCompraVersionCrear(BaseModel):
    fecha_emision: date

    igv_porcentaje: Decimal = Field(
        default=Decimal("18.0000"),
        ge=0,
        le=100,
        decimal_places=4,
    )

    datos_pdf: OrdenCompraDatosPdf

    condiciones_generales: str | None = Field(
        default=None,
        max_length=5000,
    )

    condiciones_pago: str | None = Field(
        default=None,
        max_length=3000,
    )

    plazo_entrega: str | None = Field(
        default=None,
        max_length=2000,
    )

    garantia: str | None = Field(
        default=None,
        max_length=2000,
    )

    lugar_entrega: str | None = Field(
        default=None,
        max_length=2000,
    )

    observacion: str | None = Field(
        default=None,
        max_length=5000,
    )

    comentario_version: str | None = Field(
        default=None,
        max_length=3000,
    )

    detalles: list[
        OrdenCompraVersionDetalleCrear
    ] = Field(
        min_length=1,
    )


class OrdenCompraRespuestaProveedorInterna(
    BaseModel
):
    tipo: str
    comentario: str | None
    propuesta: dict | None
    creado_en: datetime
