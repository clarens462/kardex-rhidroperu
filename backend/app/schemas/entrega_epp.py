from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


MotivoEntregaEPP = Literal[
    "DOTACION_INICIAL",
    "REPOSICION_PROGRAMADA",
    "REPOSICION_ANTICIPADA",
    "CAMBIO_TALLA",
    "PERDIDA",
    "DETERIORO",
    "OTRO",
]


class EntregaEPPDetalleCrear(BaseModel):
    producto_epp_id: int = Field(
        ge=1,
    )

    cantidad: Decimal = Field(
        gt=0,
        decimal_places=4,
    )

    # Si queda vacío:
    # - primera entrega -> DOTACION_INICIAL
    # - si ya venció vida útil -> REPOSICION_PROGRAMADA
    # - si todavía no vence, el sistema pedirá
    #   motivo explícito + justificación.
    motivo_entrega: MotivoEntregaEPP | None = None

    justificacion: str | None = Field(
        default=None,
        max_length=2000,
    )


class EntregaEPPCrear(BaseModel):
    fecha: date

    trabajador_id: int = Field(
        ge=1,
    )

    # El trabajador NO tiene proyecto permanente.
    # El proyecto pertenece al evento de entrega.
    proyecto_id: int | None = Field(
        default=None,
        ge=1,
    )

    tipo_documento: str = Field(
        default="FICHA_EPP",
        min_length=1,
        max_length=30,
    )

    # Puede omitirse.
    # El backend generará EPP-00000123, etc.
    numero_documento: str | None = Field(
        default=None,
        max_length=60,
    )

    observacion: str | None = Field(
        default=None,
        max_length=2000,
    )

    detalles: list[
        EntregaEPPDetalleCrear
    ] = Field(
        min_length=1,
    )


class EntregaEPPFIFORespuesta(BaseModel):
    lote_id: int
    fecha_entrada: date
    tipo_entrada: str

    cantidad_consumida: Decimal

    costo_unitario_real: Decimal
    costo_total_real: Decimal


class EntregaEPPDetalleRespuesta(BaseModel):
    entrega_epp_detalle_id: int
    movimiento_detalle_id: int

    producto_epp_id: int
    producto_id: int

    tipo_epp_id: int
    tipo_epp: str

    codigo: str
    descripcion: str
    talla: str | None

    cantidad: Decimal

    en_matriz: bool
    cantidad_requerida_matriz: int | None

    motivo_entrega: str
    justificacion: str | None

    vida_util_valor_aplicada: int | None
    vida_util_unidad_aplicada: str | None

    fecha_ultima_entrega_tipo: date | None
    fecha_reposicion_anterior: date | None

    proxima_reposicion: date | None

    costo_unitario_promedio: Decimal
    costo_total: Decimal

    stock_anterior: Decimal
    stock_nuevo: Decimal

    lotes_consumidos: int

    fifo: list[
        EntregaEPPFIFORespuesta
    ]


class EntregaEPPRespuesta(BaseModel):
    movimiento_id: int
    entrega_epp_id: int

    fecha: date

    trabajador_id: int
    trabajador: str

    cargo_id: int | None
    matriz_epp_id: int | None

    proyecto_id: int | None

    almacen_codigo: str

    tipo_documento: str
    numero_documento: str

    total_productos: int

    cantidad_total: Decimal
    costo_total: Decimal

    detalles: list[
        EntregaEPPDetalleRespuesta
    ]