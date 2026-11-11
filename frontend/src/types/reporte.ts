export interface ReporteFiltros {
  fecha_desde?: string;
  fecha_hasta?: string;
  proyecto_id?: number;
  proveedor_id?: number;
  almacen_id?: number;
}

export interface ReportePeriodo {
  fecha_desde: string;
  fecha_hasta: string;
  anterior_desde: string;
  anterior_hasta: string;
}

export interface ReporteInventarioKpis {
  total_movimientos: number;
  valor_movido: number | string;
  compras_valor: number | string;
  entregas_valor: number | string;
  devoluciones_valor: number | string;
  apertura_valor: number | string;
  consumo_neto: number | string;
  ajustes_positivos_valor: number | string;
  ajustes_negativos_valor: number | string;
  variacion_consumo_pct: number | null;
}

/** UAT-009: totales del periodo anterior de igual duración (opcional: un servidor anterior no lo envía). */
export interface ReporteKpisAnterior {
  total_movimientos: number;
  compras_valor: number | string;
  entregas_valor: number | string;
  devoluciones_valor: number | string;
  consumo_neto: number | string;
}

export interface ReporteTendenciaItem {
  periodo: string;
  compras: number | string;
  entregas: number | string;
  devoluciones: number | string;
  apertura: number | string;
  ajustes: number | string;
}

export interface ReporteDistribucionItem {
  tipo: string;
  movimientos: number;
  valor: number | string;
}

export interface ReporteProyectoItem {
  proyecto_id: number;
  nombre: string;
  valor_consumo: number | string;
}

export interface ReporteProductoItem {
  producto_id: number;
  codigo: string;
  descripcion: string;
  unidad: string;
  cantidad_neta: number | string;
  valor_consumo: number | string;
}

export interface ReporteProveedorItem {
  proveedor_id: number;
  razon_social: string;
  compras: number;
  valor_compras: number | string;
}

/** UAT-009B: listas completas (hasta `limite`) para rankings inversos, Pareto, devoluciones y movimientos por tipo. */
export interface ReporteAnaliticaProyecto {
  proyecto_id: number;
  nombre: string;
  valor_entregas: number | string;
  valor_devoluciones: number | string;
  valor_consumo: number | string;
}

export interface ReporteAnaliticaProducto {
  producto_id: number;
  codigo: string;
  descripcion: string;
  unidad: string;
  cantidad_neta: number | string;
  cantidad_devuelta: number | string;
  valor_entregas: number | string;
  valor_devoluciones: number | string;
  valor_consumo: number | string;
}

export interface ReporteMovimientoTipo {
  tipo: string;
  movimientos: number;
  valor: number | string;
}

export interface ReporteAnalitica {
  limite: number;
  truncado: boolean;
  proyectos: ReporteAnaliticaProyecto[];
  productos: ReporteAnaliticaProducto[];
  proveedores: ReporteProveedorItem[];
  movimientos_tipo: ReporteMovimientoTipo[];
}

export interface ReporteInventario {
  periodo: ReportePeriodo;
  kpis: ReporteInventarioKpis;
  tendencia: ReporteTendenciaItem[];
  distribucion: ReporteDistribucionItem[];
  top_proyectos: ReporteProyectoItem[];
  top_productos: ReporteProductoItem[];
  top_proveedores: ReporteProveedorItem[];
  hallazgos: string[];
  anterior?: ReporteKpisAnterior | null;
  analitica?: ReporteAnalitica | null;
}

export interface ReporteCatalogoItem {
  id: number;
  nombre: string;
  codigo: string | null;
  estado: string;
}

export interface ReporteCatalogos {
  almacenes: ReporteCatalogoItem[];
  proyectos: ReporteCatalogoItem[];
  proveedores: ReporteCatalogoItem[];
}
