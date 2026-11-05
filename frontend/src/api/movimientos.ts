import { api } from "./client";

import type {
  MovimientoCompleto,
  MovimientoFiltros,
  MovimientoListado,
  MovimientoProveedor,
} from "../types/movimiento";

export async function obtenerMovimiento(id:number,signal?:AbortSignal):Promise<MovimientoCompleto>{
  return (await api.get<MovimientoCompleto>(`/api/movimientos/${id}`,{signal})).data;
}


export async function listarMovimientos(
  filtros: MovimientoFiltros = {},
  signal?: AbortSignal,
): Promise<MovimientoListado> {
  const response =
    await api.get<MovimientoListado>(
      "/api/movimientos",
      {
        params: {
          buscar:
            filtros.buscar?.trim() ||
            undefined,

          tipo:
            filtros.tipo ||
            undefined,

          proyecto_id:
            filtros.proyecto_id ||
            undefined,

          proveedor_id:
            filtros.proveedor_id ||
            undefined,


          fecha_desde:
            filtros.fecha_desde ||
            undefined,

          fecha_hasta:
            filtros.fecha_hasta ||
            undefined,

          pagina:
            filtros.pagina ?? 1,

          limite:
            filtros.limite ?? 20,
        },
        signal,
      },
    );

  return response.data;
}



export async function listarProveedoresMovimiento():
Promise<MovimientoProveedor[]> {
  const response =
    await api.get<MovimientoProveedor[]>(
      "/api/movimientos/catalogos/proveedores",
    );

  return response.data;
}
