import { api } from './client';

export interface EventoAuditoria {id:number;usuario_id:number|null;usuario:string|null;usuario_nombre:string|null;accion:string;entidad:string;entidad_id:number|null;detalle:string|null;fecha_hora:string}
export interface AuditoriaListado {total:number;pagina:number;limite:number;total_paginas:number;items:EventoAuditoria[]}
export async function listarAuditoria(params:URLSearchParams,signal?:AbortSignal):Promise<AuditoriaListado>{
  return (await api.get<AuditoriaListado>('/api/auditoria',{params,signal})).data;
}
