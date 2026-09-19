export interface MovimientoResumen {
  id: number;
  fecha: string;
  tipo: string;

  almacen_codigo: string;
  almacen_nombre: string;

  proyecto: string | null;
  proveedor: string | null;

  tipo_documento: string | null;
  numero_documento: string | null;

  motivo: string | null;

  usuario_id: number | null;
  usuario: string | null;
  usuario_nombre: string | null;
  usuario_rol: string | null;

  estado: string;
  origen: string;

  productos: number;
  cantidad_total: number | string;
  costo_total: number | string;
}

export interface MovimientoProveedor {
  id: number;
  razon_social: string;
  estado: string;
}


export interface MovimientoListado {
  total: number;
  pagina: number;
  limite: number;
  items: MovimientoResumen[];
}

export interface MovimientoFiltros {
  buscar?: string;
  tipo?: string;
  proyecto_id?: number;
  proveedor_id?: number;
  fecha_desde?: string;
  fecha_hasta?: string;
  pagina?: number;
  limite?: number;
}
