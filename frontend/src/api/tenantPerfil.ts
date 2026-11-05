import { api } from './client';

export interface PerfilTenant {
  tenant_id: number;
  nombre: string;
  version: number;
  tiene_logo: boolean;
  puede_editar: boolean;
  correo_corporativo?: string | null;
  telefono?: string | null;
  sitio_web?: string | null;
  pais?: string | null;
  idioma?: string | null;
  zona_horaria?: string | null;
  opciones?: { paises: Array<{ codigo: string; nombre: string }>; idiomas: Array<{ codigo: string; nombre: string }>; zonas_horarias: string[] };
}
export type CambiosPerfilTenant = Partial<Pick<PerfilTenant, 'nombre' | 'correo_corporativo' | 'telefono' | 'sitio_web' | 'pais' | 'idioma' | 'zona_horaria'>>;
const ruta = '/api/tenant/perfil';
export const consultarPerfilTenant = (signal: AbortSignal) => api.get<PerfilTenant>(ruta, { signal }).then(r => r.data);
export const consultarLogoTenant = (signal: AbortSignal) => api.get<Blob>(`${ruta}/logo`, { signal, responseType: 'blob' }).then(r => r.data);
export const guardarNombreTenant = (nombre: string, version: number, signal: AbortSignal) =>
  guardarPerfilTenant({ nombre }, version, signal);
export const guardarPerfilTenant = (cambios: CambiosPerfilTenant, version: number, signal: AbortSignal) =>
  api.patch<PerfilTenant>(ruta, cambios, { signal, headers: { 'If-Match': `"${version}"` } }).then(r => r.data);
export const subirLogoTenant = (archivo: File, version: number, signal: AbortSignal) => {
  const data = new FormData(); data.append('archivo', archivo);
  return api.post<PerfilTenant>(`${ruta}/logo`, data, { signal, headers: { 'Content-Type': undefined, 'If-Match': `"${version}"` } }).then(r => r.data);
};
export const eliminarLogoTenant = (version: number, signal: AbortSignal) =>
  api.delete<PerfilTenant>(`${ruta}/logo`, { signal, headers: { 'If-Match': `"${version}"` } }).then(r => r.data);
