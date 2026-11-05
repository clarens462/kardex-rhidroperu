import { api } from './client';
import { compartirLectura } from './lecturasSesion';
import type { Ubicacion } from './ubigeo';

export interface Almacen {
  id: number; codigo: string; nombre: string; activo: boolean;
  creado_en: string; actualizado_en: string; editar: boolean; cambiar_estado: boolean; rol_operativo?: RolOperativo | null; rol_efectivo?: RolOperativo | null;
  direccion: string | null; ubigeo: string | null; codigo_establecimiento_sunat: string | null; ubicacion: Ubicacion | null;
}
export interface AlmacenDatos {
  rol_operativo?: RolOperativo | null;
  codigo: string; nombre: string; activo: boolean; generar_codigo?: boolean;
  direccion: string; ubigeo: string | null; codigo_establecimiento_sunat: string;
}
const ubicacion = (d: AlmacenDatos) => ({ direccion: d.direccion.trim() || null, ubigeo: d.ubigeo, codigo_establecimiento_sunat: d.codigo_establecimiento_sunat.trim() || null });
export interface CapacidadesAlmacenes { ver: boolean; crear: boolean }
const base = '/api/almacenes';
export async function capacidadesAlmacenes(): Promise<CapacidadesAlmacenes> {
  return compartirLectura(base + '/capacidades', async () => (await api.get(base + '/capacidades')).data);
}
export function listarAlmacenes(): Promise<Almacen[]> { return compartirLectura(base, async () => (await api.get(base)).data); }
export async function guardarAlmacen(datos: AlmacenDatos, original?: Almacen): Promise<Almacen> {
  return (await (original ? api.patch(`${base}/${original.id}`, {
    codigo: datos.codigo, nombre: datos.nombre, rol_operativo: datos.rol_operativo ?? null, actualizado_en: original.actualizado_en, ...ubicacion(datos),
  }) : api.post(base, { ...datos, ...ubicacion(datos), codigo: datos.generar_codigo ? undefined : datos.codigo }))).data;
}
export async function estadoAlmacen(original: Almacen): Promise<Almacen> {
  return (await api.patch(`${base}/${original.id}/estado`, {
    activo: !original.activo, actualizado_en: original.actualizado_en,
  })).data;
}

export type RolOperativo = 'PRINCIPAL' | 'EPP' | 'BOTIQUIN' | 'KIT' | 'HSE_GENERAL';
export const ROLES_OPERATIVOS: Record<RolOperativo, string> = { PRINCIPAL: 'Almacén principal', EPP: 'Inventario de EPP', BOTIQUIN: 'Inventario de botiquines', KIT: 'Inventario de kits antiderrame', HSE_GENERAL: 'Inventario HSE general' };
export type AlmacenesOperativos = Record<RolOperativo, { id: number; codigo: string; nombre: string } | null>;
export function almacenesOperativos(): Promise<AlmacenesOperativos> { return compartirLectura(base + '/operativos', async () => (await api.get(base + '/operativos')).data); }
