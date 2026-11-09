import { api, ArchivoDescargaError, obtenerArchivoApi } from "./client";

export type OrdenCompraAccion = 'enviar-aprobacion' | 'aprobar' | 'enviar-proveedor' | 'registrar-aceptacion';

export async function aceptacionInternaDisponible() {
  const { data } = await api.get<{ disponible: boolean }>('/api/ordenes-compra/capacidades/aceptacion-interna');
  return data.disponible;
}

export async function crearVersionOrden(id: number, datos: Omit<OrdenCompraCrear, 'empresa_compradora_id'> & { comentario_version: string; detalles: (OrdenCompraCrear['detalles'][number] & { precio_unitario?: number })[] }) {
  const { data } = await api.post<OrdenCompra>(`/api/ordenes-compra/${id}/nueva-version`, datos);
  return data;
}

export async function ejecutarAccionOrden(id: number, accion: OrdenCompraAccion, comentario: string) {
  const { data } = await api.post<{ estado_nuevo: string }>(`/api/ordenes-compra/${id}/${accion}`, { comentario: comentario.trim() || null });
  return data;
}

export async function descargarPdfOrden(id: number): Promise<void> {
  // UAT-001: no Content-Disposition requested (antivirus web filters blank it); never save a non-PDF.
  const data = await obtenerArchivoApi(`/api/ordenes-compra/${id}/pdf`);
  const firma = new TextDecoder().decode(await data.slice(0, 5).arrayBuffer());
  if (firma !== '%PDF-') throw new ArchivoDescargaError('El PDF de la orden llegó vacío o dañado. Un antivirus o filtro web del equipo pudo bloquear la descarga; intenta nuevamente o revisa su configuración.');
  const url = URL.createObjectURL(data);
  const link = document.createElement('a');
  link.href = url; link.download = `orden-compra-${id}.pdf`; link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 60000);
}

import type {
  OrdenCompra,
  OrdenCompraListado,
  OrdenCompraCrear,
} from "../types/ordenCompra";


export async function obtenerOrdenesCompraCotizacion(
  cotizacionId: number,
): Promise<OrdenCompraListado> {

  const response =
    await api.get<OrdenCompraListado>(
      `/api/cotizaciones/${cotizacionId}/ordenes-compra`,
    );

  return response.data;
}



export interface OrdenCompraDetalleCrear {
  cotizacion_detalle_id: number;
  cantidad: number;
  descripcion?: string | null;
}



export async function crearOrdenCompra(
  cotizacionId: number,
  datos: OrdenCompraCrear,
): Promise<OrdenCompra> {

  const response =
    await api.post<OrdenCompra>(
      `/api/cotizaciones/${cotizacionId}/orden-compra`,
      datos,
    );

  return response.data;
}



export async function obtenerOrdenCompra(
  ordenCompraId: number,
): Promise<OrdenCompra> {

  const response =
    await api.get<OrdenCompra>(
      `/api/ordenes-compra/${ordenCompraId}`,
    );

  return response.data;
}

export interface DetalleRecepcionPago { id: number; cotizacion_detalle_id: number; producto_id: number; cantidad: string | number; cantidad_recibida: string | number; cantidad_reservada: string | number; cantidad_pendiente: string | number }
export interface RecepcionRegistrada { id: string; fecha: string; estado: string; movimiento_id: number | null; pendiente_id: number | null; numero_documento: string | null; observacion: string | null; detalles: { pago_detalle_id: number; cotizacion_detalle_id: number; producto_id: number; cantidad: string | number }[] }
export interface PagoRegistrado { id: number; fecha: string; medio_pago: string; numero_operacion: string | null; monto: string | number; estado: string; compra_movimiento_id: number | null; detalles_pagados: DetalleRecepcionPago[]; recepciones: RecepcionRegistrada[]; recepcion_completa: boolean; recepcion_habilitada: boolean }
export interface PagosOrdenResumen { recepcion_permitida: boolean; moneda: string; total_oc: string | number; importe_pagado: string | number; saldo_pendiente: string | number; estado_pago: 'SIN_PAGO' | 'PAGO_PARCIAL' | 'PAGADA'; pagos: PagoRegistrado[] }
export async function obtenerPagosOrden(id: number) { return (await api.get<PagosOrdenResumen>(`/api/ordenes-compra/${id}/pagos`)).data; }
export async function registrarPagoOrden(id: number, datos: { fecha: string; medio_pago: string; numero_operacion: string; observacion: string | null; detalles: { cotizacion_detalle_id: number; cantidad: number }[]; archivo: File }) {
  const form = new FormData();
  form.append('fecha', datos.fecha); form.append('medio_pago', datos.medio_pago); form.append('numero_operacion', datos.numero_operacion);
  if (datos.observacion) form.append('observacion', datos.observacion);
  form.append('detalles_json', JSON.stringify(datos.detalles)); form.append('archivo', datos.archivo);
  return (await api.post(`/api/ordenes-compra/${id}/pagos`, form, { headers: { 'Content-Type': 'multipart/form-data' } })).data;
}

export interface EmpresaCompradoraOpcion { id: number; nombre: string; ruc: string | null; completa: boolean }
export async function obtenerCompradorasCotizacion(id: number) { return (await api.get<EmpresaCompradoraOpcion[]>(`/api/cotizaciones/${id}/empresas-compradoras`)).data; }
