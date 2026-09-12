import { api } from "./client";

import type {
  DocumentoCompra,
  DocumentoCompraSubir,
  DocumentosCompraListado,
} from "../types/documentoCompra";


export async function subirDocumentoCompra(
  datos: DocumentoCompraSubir,
): Promise<DocumentoCompra> {
  const formData = new FormData();

  formData.append(
    "tipo_documento",
    datos.tipo_documento,
  );

  if (
    datos.numero_documento &&
    datos.numero_documento.trim()
  ) {
    formData.append(
      "numero_documento",
      datos.numero_documento.trim(),
    );
  }

  if (
    datos.observacion &&
    datos.observacion.trim()
  ) {
    formData.append(
      "observacion",
      datos.observacion.trim(),
    );
  }

  formData.append(
    "archivo",
    datos.archivo,
  );

  const response =
    await api.post<DocumentoCompra>(
      `/api/compras/${datos.movimiento_id}/documentos`,
      formData,
      {
        headers: {
          "Content-Type":
            "multipart/form-data",
        },
      },
    );

  return response.data;
}


export async function listarDocumentosCompra(
  movimientoId: number,
): Promise<DocumentosCompraListado> {
  const response =
    await api.get<DocumentosCompraListado>(
      `/api/compras/${movimientoId}/documentos`,
    );

  return response.data;
}


export async function abrirDocumentoCompra(
  documentoId: number,
): Promise<void> {
  const response = await api.get(
    `/api/compras/documentos/${documentoId}/archivo`,
    {
      responseType: "blob",
    },
  );

  const url = URL.createObjectURL(
    response.data,
  );

  window.open(
    url,
    "_blank",
    "noopener,noreferrer",
  );

  window.setTimeout(
    () => URL.revokeObjectURL(url),
    60000,
  );
}
