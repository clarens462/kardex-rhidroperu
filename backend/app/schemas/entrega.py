from typing import Literal
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator


class EntregaDetalleCrear(BaseModel):
    producto_id: int

    cantidad: Decimal = Field(
        gt=0,
        decimal_places=2,
    )


class ExcepcionSinGre(BaseModel):
    codigo: Literal['SIN_TRASLADO_EXTERNO', 'RECOJO_POR_DESTINATARIO', 'OTRA_AUTORIZADA']
    motivo: str = Field(min_length=10, max_length=500)


class EntregaCrear(BaseModel):
    fecha: date

    proyecto_id: int

    # Solo clientes históricos y la vía GRE, que usa el correlativo oficial. Una entrega nueva no lleva documento propio.
    tipo_documento: str | None = Field(
        default=None,
        min_length=1,
        max_length=30,
    )

    numero_documento: str | None = Field(
        default=None,
        min_length=1,
        max_length=60,
    )

    observacion: str | None = None

    detalles: list[EntregaDetalleCrear] = Field(
        min_length=1,
    )

    clave_idempotencia: str | None = Field(
        default=None,
        min_length=16,
        max_length=64,
        pattern=r'^[A-Za-z0-9-]+$',
    )

    guia_id: int | None = Field(default=None, gt=0)

    excepcion_gre: ExcepcionSinGre | None = None

    # GRE emitida en SUNAT fuera de Kardex, ya verificada por otra persona.
    gre_externa_id: int | None = Field(default=None, gt=0)

    # UAT-004: GRE simulada con aceptación simulada y aprobación de ensayo; solo en una instancia sintética autorizada.
    gre_simulada_id: int | None = Field(default=None, gt=0)

    @model_validator(mode='after')
    def documento_completo(self):
        if (self.tipo_documento is None) != (self.numero_documento is None):
            raise ValueError('tipo_documento y numero_documento van juntos.')
        if self.numero_documento is not None and (self.guia_id or self.excepcion_gre or self.gre_externa_id or self.gre_simulada_id or self.clave_idempotencia):
            raise ValueError('Una salida con clave no lleva documento propio.')
        return self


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

    tipo_documento: str | None
    numero_documento: str | None

    total_productos: int

    cantidad_total: Decimal
    costo_total: Decimal

    detalles: list[EntregaDetalleRespuesta]

    # True si la clave ya se había procesado: es el resultado original, sin otra salida.
    repetida: bool = False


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
