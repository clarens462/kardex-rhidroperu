from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class ReportePeriodo(BaseModel):
    fecha_desde: date
    fecha_hasta: date
    anterior_desde: date
    anterior_hasta: date


class ReporteInventarioKpis(BaseModel):
    total_movimientos: int
    valor_movido: Decimal
    compras_valor: Decimal
    entregas_valor: Decimal
    devoluciones_valor: Decimal
    apertura_valor: Decimal
    consumo_neto: Decimal
    ajustes_positivos_valor: Decimal
    ajustes_negativos_valor: Decimal
    variacion_consumo_pct: float | None


class ReporteKpisAnterior(BaseModel):
    """UAT-009: los mismos totales para el periodo anterior de igual duración (ya calculados para la variación del consumo)."""
    total_movimientos: int
    compras_valor: Decimal
    entregas_valor: Decimal
    devoluciones_valor: Decimal
    consumo_neto: Decimal


class ReporteTendenciaItem(BaseModel):
    periodo: str
    compras: Decimal
    entregas: Decimal
    devoluciones: Decimal
    apertura: Decimal
    ajustes: Decimal


class ReporteDistribucionItem(BaseModel):
    tipo: str
    movimientos: int
    valor: Decimal


class ReporteProyectoItem(BaseModel):
    proyecto_id: int
    nombre: str
    valor_consumo: Decimal


class ReporteProductoItem(BaseModel):
    producto_id: int
    codigo: str
    descripcion: str
    unidad: str
    cantidad_neta: Decimal
    valor_consumo: Decimal


class ReporteProveedorItem(BaseModel):
    proveedor_id: int
    razon_social: str
    compras: int
    valor_compras: Decimal


class ReporteAnaliticaProyecto(BaseModel):
    """UAT-009B: proyecto con actividad de consumo (entregas o devoluciones) en el periodo."""
    proyecto_id: int
    nombre: str
    valor_entregas: Decimal
    valor_devoluciones: Decimal
    valor_consumo: Decimal


class ReporteAnaliticaProducto(BaseModel):
    """UAT-009B: producto con actividad de consumo en el periodo, con lo entregado y lo devuelto."""
    producto_id: int
    codigo: str
    descripcion: str
    unidad: str
    cantidad_neta: Decimal
    cantidad_devuelta: Decimal
    valor_entregas: Decimal
    valor_devoluciones: Decimal
    valor_consumo: Decimal


class ReporteMovimientoTipo(BaseModel):
    """UAT-009B: movimientos confirmados y valor por tipo de movimiento, sin agrupar los ajustes."""
    tipo: str
    movimientos: int
    valor: Decimal


class ReporteAnalitica(BaseModel):
    """UAT-009B: listas completas (hasta 'limite' filas) para rankings inversos, Pareto y devoluciones.
    Solo lectura y con los mismos filtros del reporte; 'truncado' avisa si alguna lista llegó al límite."""
    limite: int
    truncado: bool
    proyectos: list[ReporteAnaliticaProyecto]
    productos: list[ReporteAnaliticaProducto]
    proveedores: list[ReporteProveedorItem]
    movimientos_tipo: list[ReporteMovimientoTipo]


class ReporteInventarioRespuesta(BaseModel):
    periodo: ReportePeriodo
    kpis: ReporteInventarioKpis
    tendencia: list[ReporteTendenciaItem]
    distribucion: list[ReporteDistribucionItem]
    top_proyectos: list[ReporteProyectoItem]
    top_productos: list[ReporteProductoItem]
    top_proveedores: list[ReporteProveedorItem]
    hallazgos: list[str]
    anterior: ReporteKpisAnterior | None = None
    analitica: ReporteAnalitica | None = None


class ReporteCatalogoItem(BaseModel):
    id: int
    nombre: str
    codigo: str | None = None
    estado: str


class ReporteInventarioCatalogos(BaseModel):
    almacenes: list[ReporteCatalogoItem]
    proyectos: list[ReporteCatalogoItem]
    proveedores: list[ReporteCatalogoItem]
