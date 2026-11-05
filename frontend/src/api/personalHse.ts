import { api } from './client';
import { compartirLectura } from './lecturasSesion';

export interface CargoHse {
  id: number; nombre: string; descripcion: string | null; activo: boolean;
  total_trabajadores_activos: number; total_matrices_activas: number;
}
export interface TrabajadorHse {
  id: number; documento: string | null; nombre_completo: string; cargo_id: number | null;
  cargo: string | null; area: string | null; telefono: string | null;
  fecha_ingreso: string | null; observacion: string | null; activo: boolean;
}
export type TrabajadorHseDatos = Omit<TrabajadorHse, 'id' | 'cargo' | 'activo'>;
export type CargoHseDatos = Pick<CargoHse, 'nombre' | 'descripcion'>;

export async function listarTrabajadoresHse(signal?: AbortSignal) {
  const load = async () => (await api.get<TrabajadorHse[]>('/api/epp/trabajadores', { params: { solo_activos: false }, signal })).data;
  return signal ? load() : compartirLectura('/api/epp/trabajadores?solo_activos=false', load);
}
export async function listarCargosHse(signal?: AbortSignal) {
  const load = async () => (await api.get<CargoHse[]>('/api/epp/cargos', { params: { solo_activos: false }, signal })).data;
  return signal ? load() : compartirLectura('/api/epp/cargos?solo_activos=false', load);
}
export async function guardarTrabajadorHse(datos: TrabajadorHseDatos, id?: number, original?: TrabajadorHseDatos, maestro = false) {
  const cambios = original ? Object.fromEntries(Object.entries(datos).filter(([key, value]) => value !== original[key as keyof TrabajadorHseDatos])) : datos;
  return id === undefined ? (await api.post<TrabajadorHse>(maestro ? '/api/configuracion/trabajadores/manual' : '/api/epp/trabajadores', datos)).data :
    (await api.patch<TrabajadorHse>(`/api/epp/trabajadores/${id}`, cambios)).data;
}
export async function guardarCargoHse(datos: CargoHseDatos, id?: number) {
  return id === undefined ? (await api.post<CargoHse>('/api/epp/cargos', datos)).data :
    (await api.patch<CargoHse>(`/api/epp/cargos/${id}`, datos)).data;
}
export async function cambiarEstadoPersonalHse(tipo: 'trabajadores' | 'cargos', id: number, activo: boolean) {
  await api.patch(`/api/epp/${tipo}/${id}`, { activo });
}
