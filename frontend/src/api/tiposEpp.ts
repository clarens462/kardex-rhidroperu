import { api } from './client';

export interface TipoEpp {
  id: number; codigo: string; nombre: string; categoria: string | null;
  vida_util_valor: number | null; vida_util_unidad: string | null;
  factor_riesgo: string | null; descripcion_riesgo: string | null;
  uso: string | null; especificaciones: string | null; norma: string | null; activo: boolean;
}
export async function listarTiposEpp(signal?: AbortSignal) {
  return (await api.get<TipoEpp[]>('/api/epp/tipos', {params:{solo_activos:false},signal})).data;
}
