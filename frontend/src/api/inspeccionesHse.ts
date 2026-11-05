import { api } from './client';

export interface RespuestaControlHse {checklist_item_id:number;cumple?:boolean|null;cantidad_actual?:number|null;estado_item?:string|null;fecha_vencimiento?:string|null;observacion?:string|null}
export interface InspeccionDetalleHse {
  id:number;checklist_item_id:number;codigo:string;descripcion:string;tipo_control:string;producto_id:number|null;producto_codigo:string|null;producto_descripcion:string|null;
  obligatorio:boolean;cantidad_requerida:number|string|null;unidad:string|null;cumple:boolean|null;cantidad_actual:number|string|null;estado_item:string|null;fecha_vencimiento:string|null;
  resultado_item:string;requiere_reposicion:boolean;cantidad_reponer:number|string;observacion:string|null;
}
export interface InspeccionHse {
  id:number;activo_hse_id:number;activo_codigo:string;activo_tipo:string;activo_nombre:string;checklist_id:number;checklist_codigo:string;checklist_version:number;checklist_nombre:string;
  asignacion_id:number|null;proyecto_id:number|null;responsable_trabajador_id:number|null;ubicacion:string|null;fecha:string;inspector_trabajador_id:number|null;inspector:string|null;
  estado_resultado:string;observacion_general:string|null;total_items:number;total_conformes:number;total_observados:number;total_no_conformes:number;total_no_evaluados:number;total_reposiciones:number;
  detalles:InspeccionDetalleHse[];reposiciones:Array<{inspeccion_detalle_id:number;checklist_item_id:number;producto_id:number;producto_codigo:string;producto_descripcion:string;cantidad_reponer:number|string;unidad:string|null}>;
}
export interface InspeccionResumenHse {id:number;fecha:string;checklist_id:number;checklist_codigo:string;checklist_version:number;estado_resultado:string;inspector_trabajador_id:number|null;inspector:string|null;total_reposiciones:number}
export interface HistorialInspeccionesHse {activo_hse_id:number;activo_codigo:string;total_inspecciones:number;inspecciones:InspeccionResumenHse[]}
export async function obtenerInspeccionHse(id:number){return (await api.get<InspeccionHse>(`/api/hse/inspecciones/${id}`)).data;}
export async function historialInspeccionesHse(id:number){return (await api.get<HistorialInspeccionesHse>(`/api/hse/activos/${id}/inspecciones`)).data;}
export async function crearInspeccionHse(datos:{activo_hse_id:number;fecha:string;inspector_trabajador_id:number|null;observacion_general:string|null;detalles:RespuestaControlHse[]}){
  return (await api.post<InspeccionHse>('/api/hse/inspecciones',datos)).data;
}
