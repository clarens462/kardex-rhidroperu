import { api } from './client';

export interface AreaAlmacen { almacen_id: number; codigo: string; nombre: string; activo: boolean; catalogo_abierto: boolean; producto_ids: number[] }
export interface AreaRequerimiento { id: number; codigo: string; nombre: string; habilitada: boolean; almacenes: AreaAlmacen[] }
const base = '/api/almacenes/areas-requerimiento';

export async function puedeGestionarAreas(): Promise<boolean> { return (await api.get<{ gestionar: boolean }>(base + '/capacidades')).data.gestionar; }
export async function listarAreas(): Promise<AreaRequerimiento[]> { return (await api.get(base)).data; }
export async function crearArea(codigo: string, nombre: string) { return (await api.post(base, { codigo, nombre })).data; }
export async function editarArea(id: number, nombre: string, habilitada: boolean) { return (await api.patch(`${base}/${id}`, { nombre, habilitada })).data; }
export async function asociarAlmacenArea(id: number, almacenId: number, activo: boolean, catalogo_abierto: boolean) { return (await api.put(`${base}/${id}/almacenes/${almacenId}`, { activo, catalogo_abierto })).data; }
export async function fijarProductosArea(id: number, almacenId: number, producto_ids: number[]) { return (await api.put(`${base}/${id}/almacenes/${almacenId}/productos`, { producto_ids })).data; }
