export type AjusteTipo =
  | "positivo"
  | "negativo";


export interface AjusteDetalleCrear {
  producto_id: number;
  cantidad: number;
}


export interface AjusteCrear {
  fecha: string;
  motivo: string;
  observacion?: string | null;
  numero_documento: string;
  detalles: AjusteDetalleCrear[];
}


export interface AjustePositivoDetalleRespuesta {
  detalle_id: number;
  lote_id: number;

  producto_id: number;

  codigo: string;
  descripcion: string;
  unidad: string;

  cantidad: string | number;

  costo_unitario: string | number;
  costo_total: string | number;

  metodo_valorizacion: string;

  stock_anterior: string | number;
  stock_nuevo: string | number;
}


export interface AjustePositivoRespuesta {
  movimiento_id: number;

  fecha: string;
  tipo: string;

  tipo_documento: string;
  numero_documento: string;

  motivo: string;

  total_productos: number;

  cantidad_total: string | number;
  costo_total: string | number;

  detalles: AjustePositivoDetalleRespuesta[];
}


export interface AjusteFIFORespuesta {
  lote_id: number;
  lote_legacy_id: string | null;

  fecha_entrada: string;
  tipo_entrada: string;

  cantidad_consumida: string | number;

  costo_unitario_real: string | number;
  costo_total_real: string | number;
}


export interface AjusteNegativoDetalleRespuesta {
  detalle_id: number;

  producto_id: number;
  codigo: string;
  descripcion: string;
  unidad: string;

  cantidad: string | number;

  costo_unitario_promedio: string | number;
  costo_total: string | number;

  stock_anterior: string | number;
  stock_nuevo: string | number;

  lotes_consumidos: number;

  fifo: AjusteFIFORespuesta[];
}


export interface AjusteNegativoRespuesta {
  movimiento_id: number;

  fecha: string;
  tipo: string;

  tipo_documento: string;
  numero_documento: string;

  motivo: string;

  total_productos: number;

  cantidad_total: string | number;
  costo_total: string | number;

  detalles: AjusteNegativoDetalleRespuesta[];
}


export type AjusteRespuesta =
  | AjustePositivoRespuesta
  | AjusteNegativoRespuesta;