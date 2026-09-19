import {
  api,
} from "./client";

import type {
  DevolucionCrear,
  DevolucionRespuesta,
} from "../types/devolucion";


export async function simularDevolucion(
  datos: DevolucionCrear,
): Promise<DevolucionRespuesta> {
  const response =
    await api.post<DevolucionRespuesta>(
      "/api/devoluciones/simular",
      datos,
    );

  return response.data;
}


export async function registrarDevolucion(
  datos: DevolucionCrear,
): Promise<DevolucionRespuesta> {
  const response =
    await api.post<DevolucionRespuesta>(
      "/api/devoluciones",
      datos,
    );

  return response.data;
}
