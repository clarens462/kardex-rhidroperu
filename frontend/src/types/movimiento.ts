export interface MovimientoResumen {
  id: number;
  detalle_id: number;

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

  producto_id: number;
  codigo: string;
  descripcion: string;
  marca: string | null;
  unidad: string;

  cantidad: number | string;
  costo_unitario: number | string | null;
  costo_total: number | string | null;
  metodo_valorizacion: string | null;

  productos: number;
  cantidad_total: number | string;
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

export interface MovimientoDetalleCompleto {
  id:number;producto_id:number;codigo:string;descripcion:string;marca:string|null;unidad:string;
  cantidad:number|string;costo_unitario:number|string|null;costo_total:number|string|null;
  metodo_valorizacion:string|null;cantidad_fifo:number|string;costo_fifo_total:number|string;
  fifo:{consumo_id:number;lote_id:number;fecha_entrada:string;tipo_entrada:string;documento_lote:string|null;cantidad_consumida:number|string;costo_unitario_real:number|string;costo_total_real:number|string;metodo:string}[];
  lotes_generados:{lote_id:number;fecha_entrada:string;tipo_entrada:string;cantidad_inicial:number|string;cantidad_disponible:number|string;costo_unitario:number|string}[];
}
export interface MovimientoCompleto {
  id:number;fecha:string;tipo:string;proyecto:string|null;proveedor:string|null;
  tipo_documento:string|null;numero_documento:string|null;motivo:string|null;observacion:string|null;
  usuario_nombre:string|null;usuario:string|null;usuario_rol:string|null;usuario_legacy:string|null;
  estado:string;origen:string;productos:number;cantidad_total:number|string;costo_total:number|string;
  detalles:MovimientoDetalleCompleto[];
}
