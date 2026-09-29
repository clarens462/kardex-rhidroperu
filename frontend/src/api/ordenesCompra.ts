import { api } from "./client";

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
