import { api } from "./client";

import type {
  ControlDocumentarioFiltros,
  ControlDocumentarioRespuesta,
  RevisionDocumentalCrear,
  RevisionDocumentalRespuesta,
} from "../types/controlDocumentario";


export async function obtenerControlDocumentario(
  filtros: ControlDocumentarioFiltros = {},
): Promise<ControlDocumentarioRespuesta> {
  const response =
    await api.get<ControlDocumentarioRespuesta>(
      "/api/compras/documentacion",
      {
        params: filtros,
      },
    );

  return response.data;
}


export async function revisarDocumentoCompra(
  movimientoId: number,
  datos: RevisionDocumentalCrear,
): Promise<RevisionDocumentalRespuesta> {
  const response =
    await api.patch<RevisionDocumentalRespuesta>(
      `/api/compras/documentacion/${movimientoId}/revision`,
      datos,
    );

  return response.data;
}
