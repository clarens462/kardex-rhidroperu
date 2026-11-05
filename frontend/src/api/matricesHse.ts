import { api } from './client';

export interface MatrizDetalleDatos {
  tipo_epp_id: number; cantidad_requerida: number; vida_util_valor: number | null;
  vida_util_unidad: string | null; obligatorio: boolean; observacion: string | null;
}
export interface MatrizDetalle extends MatrizDetalleDatos {
  id: number; tipo_epp_codigo: string; tipo_epp: string; categoria: string | null;
  vida_util_general_valor: number | null; vida_util_general_unidad: string | null;
}
export interface MatrizDatos {
  nombre: string; vigencia_desde: string | null; vigencia_hasta: string | null; observacion: string | null;
}
export interface MatrizHse extends MatrizDatos {
  id: number; cargo_id: number; cargo: string; activo: boolean; total_detalles: number; detalles: MatrizDetalle[];
}
export async function listarMatricesHse(signal?: AbortSignal) {
  return (await api.get<MatrizHse[]>('/api/epp/matrices',{params:{solo_activas:false},signal})).data;
}
export async function crearMatrizHse(datos: MatrizDatos & {cargo_id:number; activo:boolean; detalles:MatrizDetalleDatos[]}) {
  return (await api.post<MatrizHse>('/api/epp/matrices',datos)).data;
}
export async function editarMatrizHse(id: number, datos: Partial<MatrizDatos & {activo:boolean}>) {
  return (await api.patch<MatrizHse>(`/api/epp/matrices/${id}`,datos)).data;
}
export async function agregarDetalleMatrizHse(id: number, datos: MatrizDetalleDatos) {
  return (await api.post<MatrizHse>(`/api/epp/matrices/${id}/detalles`,datos)).data;
}
export async function editarDetalleMatrizHse(id: number, datos: Omit<MatrizDetalleDatos,'tipo_epp_id'>) {
  const {cantidad_requerida,vida_util_valor,vida_util_unidad,obligatorio,observacion} = datos;
  return (await api.patch<MatrizHse>(`/api/epp/matrices/detalles/${id}`,{cantidad_requerida,vida_util_valor,vida_util_unidad,obligatorio,observacion})).data;
}
