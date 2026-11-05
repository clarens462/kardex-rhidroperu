import { api } from "./client";

import axios from 'axios';
import type {
  DocumentoCompra,
  DocumentoCompraSubir,
  DocumentosCompraListado,
} from "../types/documentoCompra";


export async function subirDocumentoCompra(
  datos: DocumentoCompraSubir,
  onProgress?: (value:number|null)=>void,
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
        onUploadProgress:event=>onProgress?.(event.total ? Math.min(100,Math.round(event.loaded/event.total*100)) : null),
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
  const blob=await obtenerArchivoDocumentoCompra(documentoId);

  const url = URL.createObjectURL(
    blob,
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

export async function obtenerArchivoDocumentoCompra(id:number,descargar=false):Promise<Blob>{
  try{return (await api.get<Blob>(`/api/compras/documentos/${id}/archivo`,{params:{descargar},responseType:'blob'})).data;}
  catch(error){
    if(axios.isAxiosError(error)&&error.response?.data instanceof Blob){
      try{const body:unknown=JSON.parse(await error.response.data.text());if(body&&typeof body==='object'&&'detail' in body)error.response.data=body;}catch{/* Preserve the original HTTP failure. */}
    }
    throw error;
  }
}
