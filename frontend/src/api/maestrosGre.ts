import { api } from './client';

/** UAT-005: datos permanentes de la GRE en los maestros existentes (se registran una sola vez). */
export interface PesoProducto { producto_id: number; codigo: string; unidad: string; peso_bruto_unitario: string | null; unidad_peso_bruto: 'KGM' | 'TNE' | null }
export const obtenerPesoProducto = async (id: number) => (await api.get<PesoProducto>(`/api/maestros-gre/productos/${id}/peso`)).data;
export const guardarPesoProducto = async (id: number, peso_bruto_unitario: string | null, unidad_peso_bruto: 'KGM' | 'TNE' | null) =>
  (await api.put<PesoProducto>(`/api/maestros-gre/productos/${id}/peso`, { peso_bruto_unitario, unidad_peso_bruto })).data;
/** UAT-008: condición fiscal del lugar, código SUNAT (solo si es establecimiento propio) y punto de recepción interno. */
export const guardarRecepcionProyecto = async (id: number, datos: { clasificacion_ubicacion: string | null; codigo_establecimiento_sunat: string | null; punto_recepcion: string | null }) =>
  (await api.put(`/api/maestros-gre/proyectos/${id}/recepcion`, datos)).data;
export const guardarEstablecimientoProyecto = async (id: number, codigo_establecimiento_sunat: string | null) =>
  (await api.put(`/api/maestros-gre/proyectos/${id}/establecimiento`, { codigo_establecimiento_sunat })).data;
