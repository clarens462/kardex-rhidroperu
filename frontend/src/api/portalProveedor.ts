import { api, obtenerArchivoApi } from './client';
import type { EmpresaCompradoraSnapshot, OrdenCompraDetalle } from '../types/ordenCompra';

export interface OrdenProveedorResumen {
  id: number; codigo: string; version: number; fecha_emision: string; moneda: string;
  proyecto: string | null; total: number | string; estado: string;
  enviado_proveedor_en: string | null; visto_proveedor_en: string | null;
}
export interface OrdenProveedor extends OrdenProveedorResumen {
  empresa_compradora?: EmpresaCompradoraSnapshot | null;
  proveedor: string; proveedor_ruc: string | null; cotizacion_numero: string | null;
  subtotal: string | number; igv_porcentaje: string | number; igv_monto: string | number;
  condiciones_generales: string | null; condiciones_pago: string | null; plazo_entrega: string | null;
  garantia: string | null; lugar_entrega: string | null; observacion: string | null;
  respuesta_proveedor: { id: number; tipo: string; comentario: string | null; propuesta: Record<string, unknown> | null; creado_en: string } | null;
  detalles: OrdenCompraDetalle[];
}
export type AccionProveedor = 'ACEPTAR' | 'OBSERVAR' | 'RECHAZAR';
export async function obtenerMisOrdenes(signal?: AbortSignal) {
  return (await api.get<{ total: number; items: OrdenProveedorResumen[] }>('/api/proveedor/ordenes-compra', { signal })).data;
}
export async function obtenerMiOrden(id: number, signal?: AbortSignal) {
  return (await api.get<OrdenProveedor>(`/api/proveedor/ordenes-compra/${id}`, { signal })).data;
}
export async function responderMiOrden(id: number, accion: AccionProveedor, comentario: string) {
  return (await api.post<{ estado_nuevo: string; accion: AccionProveedor; comentario: string | null }>(`/api/proveedor/ordenes-compra/${id}/responder`, { accion, comentario: comentario.trim() || null })).data;
}
export async function descargarMiOrden(id: number) {
  const data = await obtenerArchivoApi(`/api/proveedor/ordenes-compra/${id}/pdf`);
  const url = URL.createObjectURL(data), link = document.createElement('a');
  link.href = url; link.download = `orden-compra-${id}.pdf`; link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 60000);
}
