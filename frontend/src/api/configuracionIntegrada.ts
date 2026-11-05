import { api } from './client';
import { compartirLectura } from './lecturasSesion';
import type { LoteInicial } from './onboardingProductos';
import type { ErrorFila } from './onboardingProductos';
export type CapacidadesConfiguracion = Record<string, boolean>;
export function capacidadesConfiguracion(): Promise<CapacidadesConfiguracion> { return compartirLectura('/api/configuracion/capacidades', async () => (await api.get('/api/configuracion/capacidades')).data); }
async function descargar(path: string, nombre: string) {
  const response = await api.get(path, { responseType: 'blob' });
  const url = URL.createObjectURL(response.data), a = document.createElement('a'); a.href = url; a.download = nombre; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
}
export function plantillaAlmacen(id: number) { return descargar(`/api/configuracion/almacenes/${id}/plantilla`, 'productos-almacen.xlsx'); }
export async function excelAlmacen(id: number, file: File, automaticos: boolean): Promise<LoteInicial> {
  return (await api.post(`/api/configuracion/almacenes/${id}/excel`, file, { params: { generar_codigos: automaticos }, headers: { 'Content-Type': 'application/octet-stream' } })).data;
}
export interface ProductoManualInicial {
  codigo: string | null; descripcion: string; unidad: string; marca: string | null;
  cantidad_inicial: string | null; costo_unitario: string | null; fecha_apertura: string | null;
}
export async function revisarProductosManuales(id: number, productos: ProductoManualInicial[], generar_codigos: boolean): Promise<LoteInicial> {
  return (await api.post(`/api/configuracion/almacenes/${id}/manual`, { productos, generar_codigos })).data;
}
export interface ImportacionPersonal {
  id: string; estado: 'VALIDADO' | 'CONFIRMADO'; contenido_hash: string; vence_en: string;
  validacion: { trabajadores: Array<{ fila: number; datos: { documento: string | null; nombre_completo: string }; cargo: string; accion: string }>; errores: ErrorFila[] } | null;
  resultado: Array<{ fila: number; id: number; nombre_completo: string; cargo: string; accion: string }>;
}
export function plantillaPersonal() { return descargar('/api/configuracion/trabajadores/plantilla', 'trabajadores.xlsx'); }
export async function validarPersonal(file: File): Promise<ImportacionPersonal> { return (await api.post('/api/configuracion/trabajadores/importaciones', file, { headers: { 'Content-Type': 'application/octet-stream' } })).data; }
export async function confirmarPersonal(batch: ImportacionPersonal): Promise<ImportacionPersonal> {
  return (await api.post(`/api/configuracion/trabajadores/importaciones/${batch.id}/confirmar`, { confirmar: true, contenido_hash: batch.contenido_hash })).data;
}
