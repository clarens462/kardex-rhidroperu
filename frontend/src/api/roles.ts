import { api } from './client';

export type RolDefinicion = { id: number; tenant_id: number; codigo: string; nombre: string; activo: boolean;
  origen: 'LEGACY' | 'SISTEMA' | 'PERSONALIZADO'; actualizado_en: string };
export type CatalogoRoles = { roles: RolDefinicion[]; puede_crear: boolean; puede_editar: boolean };
export type DatosRol = { codigo: string; nombre: string; motivo: string };
export async function listarRoles() { return (await api.get<CatalogoRoles>('/api/v2/roles')).data; }
export async function detalleRol(id: number) { return (await api.get<RolDefinicion>(`/api/v2/roles/${id}`)).data; }
export async function crearRol(datos: DatosRol) { return (await api.post<RolDefinicion>('/api/v2/roles', datos)).data; }
export async function copiarRol(id: number, datos: DatosRol) { return (await api.post<RolDefinicion>(`/api/v2/roles/${id}/copiar`, datos)).data; }
export async function editarRol(rol: RolDefinicion, nombre: string, motivo: string) {
  return (await api.patch<RolDefinicion>(`/api/v2/roles/${rol.id}`, { nombre, motivo, esperado_actualizado_en: rol.actualizado_en })).data;
}
