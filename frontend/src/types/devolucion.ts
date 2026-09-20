import type {
  OperacionPendienteInventarioRespuesta,
} from "./inventarioFisico";

export type DevolucionDecimal =
  string | number;


export interface DevolucionDetalleCrear {
  producto_id: number;
  cantidad: number;
}


export interface DevolucionCrear {
  fecha: string;
  proyecto_id: number;

  tipo_documento: string;
  numero_documento: string;

  observacion: string | null;

  detalles: DevolucionDetalleCrear[];
}


export interface DevolucionDetalleRespuesta {
  detalle_id: number;
  lote_id: number;

  producto_id: number;

  codigo: string;
  descripcion: string;
  unidad: string;

  cantidad: DevolucionDecimal;

  costo_unitario: DevolucionDecimal;
  costo_total: DevolucionDecimal;

  metodo_valorizacion: string;

  stock_anterior: DevolucionDecimal;
  stock_nuevo: DevolucionDecimal;
}


export interface DevolucionRespuesta {
  movimiento_id: number;

  fecha: string;
  tipo: string;

  proyecto_id: number;

  tipo_documento: string;
  numero_documento: string;

  total_productos: number;

  cantidad_total: DevolucionDecimal;
  costo_total: DevolucionDecimal;

  detalles: DevolucionDetalleRespuesta[];
}


export type DevolucionRegistroRespuesta =
  | DevolucionRespuesta
  | OperacionPendienteInventarioRespuesta;
