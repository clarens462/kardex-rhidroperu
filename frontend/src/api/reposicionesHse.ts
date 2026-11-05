import { api } from './client';
import type { OperacionPendienteInventarioRespuesta } from '../types/inventarioFisico';

export interface EstadoReposicionHse {
  inspeccion_detalle_id:number;inspeccion_id:number;activo_hse_id:number;activo_codigo:string;activo_tipo:string;producto_id:number;producto_codigo:string;producto_descripcion:string;unidad:string|null;
  cantidad_requerida_reponer:number|string;cantidad_repuesta_acumulada:number|string;cantidad_pendiente:number|string;completa:boolean;
}
export interface ReposicionHseResultado extends EstadoReposicionHse {
  unidad:string;
  reposicion_id:number;almacen_id:number;almacen_codigo:string;cantidad_repuesta_anterior:number|string;cantidad_repuesta:number|string;
  movimiento_id:number;movimiento_detalle_id:number;numero_documento:string;stock_anterior:number|string;stock_nuevo:number|string;costo_unitario_promedio:number|string;costo_total:number|string;
  fifo:Array<{lote_id:number;fecha_entrada:string;tipo_entrada:string;cantidad_consumida:number|string;costo_unitario:number|string;costo_total:number|string}>;
}
export type ReposicionHsePendiente=Pick<OperacionPendienteInventarioRespuesta,'id'|'estado'|'inventario_codigo'|'mensaje'>;
export async function estadoReposicionHse(id:number){return (await api.get<EstadoReposicionHse>(`/api/hse/reposiciones/detalles/${id}`)).data;}
export async function registrarReposicionHse(datos:{inspeccion_detalle_id:number;fecha:string;cantidad:number|null;observacion:string|null}){
  return (await api.post<ReposicionHseResultado|ReposicionHsePendiente>('/api/hse/reposiciones',datos)).data;
}
