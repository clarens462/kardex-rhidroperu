import { api } from "./client";

import type {
  ReporteCatalogos,
  ReporteFiltros,
  ReporteInventario,
} from "../types/reporte";


export async function obtenerCatalogosReporte():
Promise<ReporteCatalogos> {
  const response =
    await api.get<ReporteCatalogos>(
      "/api/reportes/inventario/catalogos",
    );

  return response.data;
}


export async function obtenerReporteInventario(
  filtros: ReporteFiltros = {},
  signal?: AbortSignal,
): Promise<ReporteInventario> {
  const response =
    await api.get<ReporteInventario>(
      "/api/reportes/inventario",
      {
        params: {
          fecha_desde:
            filtros.fecha_desde ||
            undefined,
          fecha_hasta:
            filtros.fecha_hasta ||
            undefined,
          proyecto_id:
            filtros.proyecto_id ||
            undefined,
          proveedor_id:
            filtros.proveedor_id ||
            undefined,
          almacen_id:
            filtros.almacen_id ||
            undefined,
        },
        signal,
      },
    );

  return response.data;
}
