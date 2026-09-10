export interface AlmacenStock {
  id: number;
  codigo: string;
  nombre: string;
}

export interface StockItem {
  stock_id: number;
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
}

export interface StockListado {
  total: number;
  pagina: number;
  limite: number;
  total_paginas: number;
  items: StockItem[];
}

export interface StockFiltros {
  buscar?: string;
  marca?: string;
  almacen?: string;
  solo_disponibles?: boolean;
  pagina?: number;
  limite?: number;
}
