import axios from 'axios';
import { api } from './client';

export type EntidadAdjunto = 'productos' | 'compras' | 'entregas' | 'devoluciones';
export interface AdjuntoOperativo {
  id: number; entidad: string; entidad_id: number; categoria: string; descripcion: string | null;
  nombre_original: string; mime_type: string; tamano_bytes: number; activo: boolean;
  reemplaza_id: number | null; subido_por_id: number; creado_en: string;
}
export interface ListadoAdjuntos { items: AdjuntoOperativo[]; total: number; puede_subir: boolean }
export async function listarAdjuntos(entidad: EntidadAdjunto, id: number, historial = true, signal?: AbortSignal) {
  return (await api.get<ListadoAdjuntos>(`/api/adjuntos/${entidad}/${id}`, { params: { historial }, signal })).data;
}
export async function subirAdjunto(entidad: EntidadAdjunto, id: number, archivo: File, descripcion: string, reemplaza?: number, progreso?: (porcentaje: number | null) => void) {
  const body = new FormData(); body.append('archivo', archivo); body.append('descripcion', descripcion.trim());
  if (reemplaza) body.append('reemplaza_id', String(reemplaza));
  return (await api.post<AdjuntoOperativo>(`/api/adjuntos/${entidad}/${id}`, body, {
    headers: { 'Content-Type': undefined },
    onUploadProgress: event => progreso?.(event.total ? Math.round(100 * event.loaded / event.total) : null),
  })).data;
}
export async function archivoAdjunto(entidad: EntidadAdjunto, id: number, descargar = false, signal?: AbortSignal): Promise<Blob> {
  try { return (await api.get<Blob>(`/api/adjuntos/${entidad}/archivo/${id}`, { params: { descargar }, responseType: 'blob', signal })).data; }
  catch (error) {
    if (axios.isAxiosError(error) && error.response?.data instanceof Blob) {
      try { error.response.data = JSON.parse(await error.response.data.text()); } catch { /* Retain the HTTP failure. */ }
    }
    throw error;
  }
}
