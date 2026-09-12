export interface DocumentoCompra {
  id: number;
  movimiento_id: number;
  expediente_compra_id: number;

  tipo_documento: string;

  nombre_original: string;
  mime_type: string;
  tamano_bytes: number;

  version: number;
  activo: boolean;

  observacion: string | null;

  usuario_subida_id: number | null;
  fecha_subida: string;

  estado_documental: string;
}

export interface DocumentoCompraItem {
  id: number;
  tipo_documento: string;

  nombre_original: string;
  mime_type: string;
  tamano_bytes: number;

  version: number;
  activo: boolean;

  observacion: string | null;

  usuario_subida_id: number | null;
  usuario_subida: string | null;

  fecha_subida: string;
}

export interface DocumentosCompraListado {
  movimiento_id: number;
  expediente_compra_id: number;

  estado_documental: string;

  total_documentos: number;

  documentos: DocumentoCompraItem[];
}

export interface DocumentoCompraSubir {
  movimiento_id: number;
  tipo_documento: string;
  numero_documento?: string | null;
  observacion?: string | null;
  archivo: File;
}
