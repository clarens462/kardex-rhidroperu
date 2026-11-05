export interface Cotizacion {

  id: number;

  requerimiento_id: number;
  requerimiento_codigo: string;

  proveedor_id: number;
  proveedor: string;

  numero: string | null;

  fecha: string;

  moneda: string;

  importe_total: string | number;

  prioridad: string;

  estado: string;

  observacion: string | null;
}


export interface CotizacionesListadoRespuesta {

  total: number;

  items: Cotizacion[];
}

export interface CotizacionCompleta extends Cotizacion {
  detalles: {
    id: number; descripcion: string; unidad: string;
    cantidad_cotizada: string | number; precio_unitario: string | number; subtotal: string | number;
  }[];
}
