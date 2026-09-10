from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class HistorialEPPDetalleItem(BaseModel):
    entrega_epp_id: int
    entrega_epp_detalle_id: int

    movimiento_id: int

    fecha: date

    proyecto_id: int | None

    tipo_documento: str | None
    numero_documento: str | None

    producto_epp_id: int
    producto_id: int

    codigo: str
    descripcion: str
    talla: str | None

    tipo_epp_id: int
    tipo_epp: str

    cantidad: Decimal

    motivo_entrega: str
    justificacion: str | None

    vida_util_valor_aplicada: int | None
    vida_util_unidad_aplicada: str | None
    proxima_reposicion: date | None

    costo_unitario: Decimal
    costo_total: Decimal


class ResumenTipoEPPItem(BaseModel):
    tipo_epp_id: int
    tipo_epp: str

    ultima_fecha: date | None
    penultima_fecha: date | None

    meses_desde_ultima: int | None

    entregado_ultimos_6_meses: bool

    vida_util_valor_ultima: int | None
    vida_util_unidad_ultima: str | None

    proxima_reposicion: date | None

    estado_reposicion: str

    ultimo_producto_epp_id: int | None
    ultimo_producto: str | None
    ultima_talla: str | None

    costo_acumulado: Decimal


class HistorialEPPTrabajadorRespuesta(BaseModel):
    trabajador_id: int
    trabajador: str

    documento: str | None

    cargo_id: int | None

    total_entregas: int
    total_detalles: int

    gasto_total: Decimal

    resumen_tipos: list[
        ResumenTipoEPPItem
    ]

    historial: list[
        HistorialEPPDetalleItem
    ]