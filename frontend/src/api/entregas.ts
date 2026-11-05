import { almacenesOperativos } from './almacenes';
import { api } from "./client";

import type {
  EntregaAnular,
  EntregaAnulacionRespuesta,
  EntregaCrear,
  EntregaRespuesta,
  EntregaStockListado,
  EntregaRegistroRespuesta,
} from "../types/entrega";


export async function buscarStockEntrega(
  buscar = "",
): Promise<EntregaStockListado> {
  const response =
    await api.get<EntregaStockListado>(
      "/api/stock",
      {
        params: {
          buscar:
            buscar.trim() ||
            undefined,
          almacen: (await almacenesOperativos()).PRINCIPAL?.codigo,
          solo_disponibles: true,
          solo_activos: true,
          pagina: 1,
          limite: 30,
        },
      },
    );

  return response.data;
}


export async function simularEntrega(
  datos: EntregaCrear,
): Promise<EntregaRespuesta> {
  const response =
    await api.post<EntregaRespuesta>(
      "/api/entregas/simular",
      datos,
    );

  return response.data;
}


export async function registrarEntrega(
  datos: EntregaCrear,
): Promise<EntregaRegistroRespuesta> {
  const response =
    await api.post<EntregaRegistroRespuesta>(
      "/api/entregas",
      datos,
    );

  return response.data;
}



export async function anularEntrega(
  movimientoId: number,
  datos: EntregaAnular,
): Promise<EntregaAnulacionRespuesta> {
  const response =
    await api.post<EntregaAnulacionRespuesta>(
      `/api/entregas/${movimientoId}/anular`,
      datos,
    );

  return response.data;
}
