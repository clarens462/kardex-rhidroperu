import { api } from "./client";

import type {
  CotizacionesListadoRespuesta,
  CotizacionCompleta,
} from "../types/cotizacion";


export async function obtenerCotizacionesRequerimiento(
  requerimientoId: number,
): Promise<CotizacionesListadoRespuesta> {

  const response =
    await api.get<CotizacionesListadoRespuesta>(
      `/api/requerimientos/${requerimientoId}/cotizaciones`,
    );

  return response.data;
}




export async function obtenerCotizacion(
  cotizacionId: number,
) {

  const response =
    await api.get<CotizacionCompleta>(
      `/api/cotizaciones/${cotizacionId}`,
    );


  return response.data;
}





export async function aprobarCotizacionPago(
  cotizacionId: number,
) {

  const response =
    await api.post(
      `/api/cotizaciones/${cotizacionId}/aprobar-pago`,
      {
        comentario: null,
      },
    );


  return response.data;
}





export async function obtenerProveedoresCotizacion() {

  const response =
    await api.get(
      "/api/cotizaciones/catalogos/proveedores",
    );

  return response.data;
}



export async function crearCotizacion(
  requerimientoId: number,
  datos: unknown,
) {

  const response =
    await api.post(
      `/api/requerimientos/${requerimientoId}/cotizaciones`,
      datos,
    );

  return response.data;
}





export async function enviarCotizacionesRevision(
  requerimientoId: number,
) {

  const response =
    await api.post(
      `/api/requerimientos/${requerimientoId}/cotizaciones/enviar-revision`,
      {
        comentario: null,
      },
    );


  return response.data;

}

