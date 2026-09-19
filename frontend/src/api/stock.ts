import { api } from "./client";
import type {
  AlmacenStock,
  StockFiltros,
  StockItem,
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



export async function actualizarStockMinimo(
  stockId: number,
  stockMinimo: number,
): Promise<StockItem> {
  const response = await api.patch<StockItem>(
    `/api/stock/${stockId}/minimo`,
    {
      stock_minimo: stockMinimo,
    },
  );

  return response.data;
}
