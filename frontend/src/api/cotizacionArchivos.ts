import { api, obtenerArchivoApi } from './client';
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
/** Authenticated private quotation file; the shared viewer verifies it before showing or saving it. */
export function obtenerArchivoCotizacion(id: number): Promise<Blob> {
  return obtenerArchivoApi(`/api/cotizaciones/${id}/archivo`);
}
