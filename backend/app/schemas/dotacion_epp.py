from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class VarianteEPPDisponible(BaseModel):
    producto_epp_id: int
    producto_id: int

    codigo: str
    descripcion: str
    marca: str | None
    talla: str | None
    unidad: str

    stock_actual: Decimal
    stock_reservado: Decimal
    stock_disponible: Decimal
    stock_minimo: Decimal

    bajo_stock_minimo: bool


class DotacionEPPItem(BaseModel):
    tipo_epp_id: int
    tipo_epp_codigo: str
    tipo_epp: str

    categoria: str | None

    obligatorio: bool
    cantidad_requerida: int

    vida_util_valor_matriz: int | None
    vida_util_unidad_matriz: str | None

    vida_util_valor_general: int | None
    vida_util_unidad_general: str | None

    observacion_matriz: str | None

    # ---------------------------------------------
    # ÚLTIMA ENTREGA
    # ---------------------------------------------

    tiene_entrega_previa: bool

    ultima_entrega_fecha: date | None
    ultima_entrega_cantidad: Decimal | None

    ultimo_producto_epp_id: int | None
    ultimo_producto: str | None
    ultima_talla: str | None

    motivo_ultima_entrega: str | None

    vida_util_valor_ultima_entrega: int | None
    vida_util_unidad_ultima_entrega: str | None

    proxima_reposicion: date | None
    dias_para_reposicion: int | None

    # ---------------------------------------------
    # ESTADO ACTUAL
    # ---------------------------------------------

    estado: str

    cantidad_por_entregar: Decimal

    cumple_dotacion: bool
    requiere_atencion: bool

    # ---------------------------------------------
    # OPCIONES DISPONIBLES EN INVENTARIO
    # ---------------------------------------------

    variantes: list[
        VarianteEPPDisponible
    ]


class DotacionEPPTrabajadorRespuesta(BaseModel):
    trabajador_id: int
    trabajador: str

    documento: str | None

    cargo_id: int
    cargo: str

    fecha_referencia: date

    matriz_epp_id: int
    matriz_epp: str

    matriz_vigencia_desde: date | None
    matriz_vigencia_hasta: date | None

    total_tipos_requeridos: int

    total_cumplidos: int
    total_pendientes: int

    total_por_vencer: int
    total_vencidos: int

    dotacion_completa: bool

    items: list[
        DotacionEPPItem
    ]