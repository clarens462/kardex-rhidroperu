import type {
  OperacionPendienteInventarioRespuesta,
} from "./inventarioFisico";

export interface EntregaStockItem {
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

export interface EntregaStockListado {
  total: number;
  pagina: number;
  limite: number;
  total_paginas: number;
  items: EntregaStockItem[];
}

export interface EntregaDetalleCrear {
  producto_id: number;
  cantidad: number;
}

export interface EntregaCrear {
  fecha: string;
  proyecto_id: number;
  observacion?: string | null;
  detalles: EntregaDetalleCrear[];
  clave_idempotencia?: string;
  guia_id?: number;
  excepcion_gre?: { codigo: string; motivo: string };
  gre_externa_id?: number;
  /** UAT-004: GRE simulada aceptada y aprobada; solo en una instancia de ensayo autorizada. */
  gre_simulada_id?: number;
}

export interface EntregaFIFO {
  lote_id: number;
  lote_legacy_id: string | null;

  fecha_entrada: string;
  tipo_entrada: string;

  cantidad_consumida: string;
  costo_unitario_real: string;
  costo_total_real: string;
}

export interface EntregaDetalleRespuesta {
  detalle_id: number;

  producto_id: number;
  codigo: string;
  descripcion: string;
  unidad: string;

  cantidad: string;

  costo_unitario_promedio: string;
  costo_total: string;

  stock_anterior: string;
  stock_nuevo: string;

  lotes_consumidos: number;
  fifo: EntregaFIFO[];
}

export interface EntregaRespuesta {
  movimiento_id: number;

  fecha: string;
  tipo: string;

  proyecto_id: number;

  tipo_documento: string | null;
  numero_documento: string | null;

  repetida?: boolean;

  total_productos: number;

  cantidad_total: string;
  costo_total: string;

  detalles: EntregaDetalleRespuesta[];
}



export interface EntregaAnular {
  motivo: string;
}

export interface EntregaAnulacionRespuesta {
  movimiento_id: number;
  numero_documento: string | null;

  estado: string;
  motivo: string;

  total_productos: number;
  cantidad_reintegrada: string;
  costo_total: string;
}


export type EntregaRegistroRespuesta =
  | EntregaRespuesta
  | OperacionPendienteInventarioRespuesta;
