import { api } from './client';

export const tiposActivosHse:Record<string,string>={EXTINTOR:'Extintor',BOTIQUIN:'Botiquín',KIT_ANTIDERRAME:'Kit antiderrame'};
export const estadosActivosHse:Record<string,string>={OPERATIVO:'Operativo',OBSERVADO:'Observado',MANTENIMIENTO:'Mantenimiento',FUERA_SERVICIO:'Fuera de servicio',BAJA:'Baja'};
export interface AsignacionHse {
  id:number;activo_hse_id:number;proyecto_id:number|null;proyecto:string|null;responsable_trabajador_id:number|null;responsable:string|null;
  ubicacion:string|null;fecha_desde:string;fecha_hasta:string|null;motivo:string|null;observacion:string|null;vigente:boolean;
}
export interface ActivoHse {
  id:number;codigo:string;qr_codigo:string|null;tipo:string;nombre:string;descripcion:string|null;marca:string|null;modelo:string|null;serie:string|null;
  producto_id:number|null;lote_origen_id:number|null;fecha_alta:string|null;fecha_baja:string|null;estado:string;observacion:string|null;activo:boolean;asignacion_actual:AsignacionHse|null;
}
export type ActivoHseCrear=Omit<ActivoHse,'id'|'fecha_baja'|'estado'|'activo'|'asignacion_actual'>;
export type ActivoHseEditar=Omit<ActivoHse,'id'|'codigo'|'tipo'|'producto_id'|'lote_origen_id'|'fecha_alta'|'asignacion_actual'>;
export interface AsignarHse {proyecto_id:number|null;responsable_trabajador_id:number|null;ubicacion:string|null;fecha_desde:string;motivo:string|null;observacion:string|null}
export interface CerrarAsignacionHse {fecha_hasta:string;motivo:string|null;observacion:string|null}
export interface HistorialActivoHse {activo:ActivoHse;total_asignaciones:number;historial:AsignacionHse[]}
export async function listarActivosHse(){return (await api.get<ActivoHse[]>('/api/hse/activos',{params:{solo_activos:false}})).data;}
export async function obtenerActivoHse(id:number){return (await api.get<ActivoHse>(`/api/hse/activos/${id}`)).data;}
export async function crearActivoHse(datos:ActivoHseCrear){return (await api.post<ActivoHse>('/api/hse/activos',datos)).data;}
export async function editarActivoHse(id:number,datos:Partial<ActivoHseEditar>){return (await api.patch<ActivoHse>(`/api/hse/activos/${id}`,datos)).data;}
export async function asignarActivoHse(id:number,datos:AsignarHse){return (await api.post<ActivoHse>(`/api/hse/activos/${id}/asignaciones`,datos)).data;}
export async function cerrarAsignacionHse(id:number,datos:CerrarAsignacionHse){return (await api.post<ActivoHse>(`/api/hse/activos/${id}/cerrar-asignacion`,datos)).data;}
export async function historialActivoHse(id:number){return (await api.get<HistorialActivoHse>(`/api/hse/activos/${id}/historial`)).data;}
