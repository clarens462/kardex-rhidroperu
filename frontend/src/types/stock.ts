export interface AlmacenStock {
  id: number;
  codigo: string;
  nombre: string;
}

export interface StockItem {
  stock_id: number | null;
  producto_id: number;

  almacen_id: number;
  almacen_codigo: string;
  almacen_nombre: string;

  codigo: string;
  descripcion: string;
  marca: string | null;
  unidad: string;

  cantidad: string;
  reservado: string;
  disponible: string;

  costo_promedio_actual: string;
  valor_stock: string;

  stock_minimo: string;
  estado_stock: "OK" | "BAJO_MINIMO" | "AGOTADO";
  faltante_minimo: string;
}

export interface StockListado {
  total: number;
  pagina: number;
  limite: number;
  total_paginas: number;

  valor_inventario: string;
  cantidad_total: string;
  reservado_total: string;
  disponible_total: string;

  registros_con_disponibilidad: number;
  registros_sin_disponibilidad: number;
  productos_bajo_minimo: number;

  items: StockItem[];
}

export interface StockFiltros {
  incluir_sin_stock?: boolean;
  buscar?: string;
  marca?: string;
  almacen?: string;
  solo_disponibles?: boolean;
  solo_bajo_minimo?: boolean;
  pagina?: number;
  limite?: number;
}
