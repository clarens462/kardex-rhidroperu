import { api } from './client';

export const tiposHallazgoMaar:Record<string,string>={ACTO_INSEGURO:'Acto inseguro',CONDICION_INSEGURA:'Condición insegura',ACTO_Y_CONDICION:'Acto y condición insegura',OBSERVACION_POSITIVA:'Observación positiva',OTRO:'Otro'};
export const riesgosMaar:Record<string,string>={BAJO:'Bajo',MEDIO:'Medio',ALTO:'Alto',CRITICO:'Crítico'};
export const estadosMaar:Record<string,string>={ABIERTO:'Abierto',EN_SEGUIMIENTO:'En seguimiento',CERRADO:'Cerrado',ANULADO:'Anulado'};
export const tiposSeguimientoMaar:Record<string,string>={SEGUIMIENTO:'Seguimiento',CORRECCION:'Corrección',VERIFICACION:'Verificación'};
export interface MaarDatos {
  fecha:string;proyecto_id:number;trabajador_observado_id:number|null;supervisor_id:number|null;tipo_hallazgo:string;nivel_riesgo:string;descripcion_hallazgo:string;
  ubicacion:string|null;accion_inmediata:string|null;accion_correctiva:string|null;responsable_accion_id:number|null;fecha_compromiso:string|null;
}
export interface Maar extends MaarDatos {
  id:number;codigo:string;proyecto:string|null;trabajador_observado:string|null;cargo_snapshot:string|null;supervisor:string|null;responsable_accion:string|null;
  estado:string;fecha_cierre:string|null;resultado_cierre:string|null;motivo_anulacion:string|null;usuario_creador_id:number|null;usuario_cierre_id:number|null;
  total_seguimientos:number;total_evidencias:number;creado_en:string;actualizado_en:string;
}
export interface SeguimientoMaarDatos {fecha:string;tipo:string;comentario:string;porcentaje_avance:number|null;responsable_id:number|null}
export interface SeguimientoMaar extends SeguimientoMaarDatos {id:number;maar_id:number;responsable:string|null;usuario_id:number|null;creado_en:string}
export interface HistorialMaar {maar:Maar;total_seguimientos:number;seguimientos:SeguimientoMaar[]}
export interface FiltrosMaar {proyecto_id?:number;estado?:string;tipo_hallazgo?:string;nivel_riesgo?:string;trabajador_observado_id?:number;fecha_desde?:string;fecha_hasta?:string}
export async function listarMaars(params:FiltrosMaar={}){return (await api.get<Maar[]>('/api/hse/maar',{params})).data;}
export async function crearMaar(datos:MaarDatos){return (await api.post<Maar>('/api/hse/maar',datos)).data;}
export async function obtenerMaar(id:number){return (await api.get<Maar>(`/api/hse/maar/${id}`)).data;}
export async function seguimientosMaar(id:number){return (await api.get<HistorialMaar>(`/api/hse/maar/${id}/seguimientos`)).data;}
export async function agregarSeguimientoMaar(id:number,datos:SeguimientoMaarDatos){return (await api.post<SeguimientoMaar>(`/api/hse/maar/${id}/seguimientos`,datos)).data;}
export async function cerrarMaar(id:number,datos:{fecha_cierre:string;resultado_cierre:string}){return (await api.post<HistorialMaar>(`/api/hse/maar/${id}/cerrar`,datos)).data;}
export async function anularMaar(id:number,motivo_anulacion:string){return (await api.post<Maar>(`/api/hse/maar/${id}/anular`,{motivo_anulacion})).data;}
