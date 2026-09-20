import { api } from "./client";

import type {
  AjusteCrear,
  AjusteNegativoRespuesta,
  AjustePositivoRespuesta,
} from "../types/ajuste";


export async function simularAjustePositivo(
  datos: AjusteCrear,
): Promise<AjustePositivoRespuesta> {
  const response =
    await api.post<AjustePositivoRespuesta>(
      "/api/ajustes/positivos/simular",
      datos,
    );

  return response.data;
}


export async function registrarAjustePositivo(
  datos: AjusteCrear,
): Promise<AjustePositivoRespuesta> {
  const response =
    await api.post<AjustePositivoRespuesta>(
      "/api/ajustes/positivos",
      datos,
    );

  return response.data;
}


export async function simularAjusteNegativo(
  datos: AjusteCrear,
): Promise<AjusteNegativoRespuesta> {
  const response =
    await api.post<AjusteNegativoRespuesta>(
      "/api/ajustes/negativos/simular",
      datos,
    );

  return response.data;
}


export async function registrarAjusteNegativo(
  datos: AjusteCrear,
): Promise<AjusteNegativoRespuesta> {
  const response =
    await api.post<AjusteNegativoRespuesta>(
      "/api/ajustes/negativos",
      datos,
    );

  return response.data;
}