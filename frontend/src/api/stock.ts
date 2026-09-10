import { api } from "./client";
import type {
  AlmacenStock,
  StockFiltros,
  StockListado,
} from "../types/stock";

export async function obtenerStock(
  filtros: StockFiltros = {},
): Promise<StockListado> {
  const response = await api.get<StockListado>(
    "/api/stock",
    {
      params: filtros,
    },
  );

  return response.data;
}

export async function obtenerAlmacenesStock(): Promise<
  AlmacenStock[]
> {
  const response = await api.get<AlmacenStock[]>(
    "/api/stock/almacenes",
  );

  return response.data;
}
