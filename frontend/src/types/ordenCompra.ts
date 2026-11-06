export interface OrdenCompraDetalle {
  id: number;
  cotizacion_detalle_id: number;

  producto_id: number;
  item_numero: number;

  descripcion: string;
  unidad: string;

  cantidad_cotizada: string | number;
  cantidad_ordenada: string | number;

  precio_unitario: string | number;
  subtotal: string | number;
}


export interface EmpresaCompradoraSnapshot { id: number; razon_social: string; ruc: string; domicilio_fiscal: string; direccion_documentos: string }

export interface OrdenCompra {
  empresa_compradora?: EmpresaCompradoraSnapshot | null;
  id: number;

  codigo: string;
  version: number;
  es_actual: boolean;

  orden_origen_id: number | null;

  requerimiento_id: number;
  requerimiento_codigo: string;

  cotizacion_id: number;
  cotizacion_numero: string | null;

  proveedor_id: number;
  proveedor: string;
  proveedor_ruc: string | null;

  proyecto_id: number | null;
  proyecto: string | null;

  almacen_destino_id: number;
  almacen_destino_codigo: string;

  fecha_emision: string;

  moneda: string;

  subtotal: string | number;
  igv_porcentaje: string | number;
  igv_monto: string | number;

  total: string | number;

  estado: string;

  datos_pdf?: Record<string, string | null>;
  condiciones_generales?: string | null;
  condiciones_pago?: string | null;
  plazo_entrega?: string | null;
  garantia?: string | null;
  lugar_entrega?: string | null;
  observacion?: string | null;

  detalles: OrdenCompraDetalle[];
}


export interface OrdenCompraListado {
  total: number;
  items: OrdenCompra[];
}


export interface OrdenCompraDetalleCrear {

  cotizacion_detalle_id: number;

  cantidad: number;

  descripcion?: string | null;

}


export interface OrdenCompraCrear {
  empresa_compradora_id: number;

  fecha_emision: string;

  igv_porcentaje: number;

  datos_pdf: Record<string, unknown>;

  detalles: OrdenCompraDetalleCrear[];

  condiciones_generales?: string | null;

  condiciones_pago?: string | null;

  plazo_entrega?: string | null;

  garantia?: string | null;

  lugar_entrega?: string | null;

}

