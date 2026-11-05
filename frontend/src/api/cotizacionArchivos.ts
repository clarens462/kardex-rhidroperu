import { api } from './client';
import type { CotizacionCompleta } from '../types/cotizacion';

export interface ArchivoCotizacion {
  id: number; nombre_original: string; mime_type: string; tamano_bytes: number;
  version: number; fecha_subida: string; observacion: string | null;
}
export interface CotizacionDocumento extends CotizacionCompleta {
  archivo_actual: ArchivoCotizacion | null;
  motivo_prioridad?: string | null;
}
export async function subirArchivoCotizacion(id: number, archivo: File, observacion: string) {
  const body = new FormData();
  body.append('archivo', archivo);
  if (observacion.trim()) body.append('observacion', observacion.trim());
  return (await api.post<ArchivoCotizacion>(`/api/cotizaciones/${id}/archivo`, body, { headers: { 'Content-Type': 'multipart/form-data' } })).data;
}
export async function descargarArchivoCotizacion(id: number, nombre: string) {
  const { data } = await api.get<Blob>(`/api/cotizaciones/${id}/archivo`, { params: { descargar: true }, responseType: 'blob' });
  const url = URL.createObjectURL(data);
  const link = document.createElement('a');
  link.href = url; link.download = nombre.replace(/[\\/:*?<>|]/g, '_'); link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 60000);
}
