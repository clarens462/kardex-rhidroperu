export type EstadoDocumental =
  | "PENDIENTE"
  | "ADJUNTA"
  | "VERIFICADA"
  | "OBSERVADA"
  | string;

export interface CompraDocumentalResumen {
  movimiento_id: number;
  expediente_compra_id: number;

  fecha: string;

  area: string;
  almacen_codigo: string;

  proveedor_id: number | null;
  proveedor: string | null;

  tipo_documento: string | null;
  numero_documento: string | null;

  estado_documental: EstadoDocumental;

  motivo_pendiente: string | null;
  observacion_contabilidad: string | null;

  costo_total: string;

  antiguedad_dias: number;
  prioridad: string;

  tiene_comprobante_principal: boolean;

  comprobante_tipo: string | null;
  comprobante_version: number | null;
  fecha_subida_comprobante: string | null;
}

export interface ControlDocumentarioRespuesta {
  total_registros: number;
  monto_total: string;
  items: CompraDocumentalResumen[];
}

export interface ControlDocumentarioFiltros {
  estado?: string;
  area?: string;
  proveedor_id?: number;
  fecha_desde?: string;
  fecha_hasta?: string;
}

export interface RevisionDocumentalCrear {
  estado: "VERIFICADA" | "OBSERVADA";
  observacion?: string | null;
}

export interface RevisionDocumentalRespuesta {
  movimiento_id: number;
  expediente_compra_id: number;

  estado_documental: string;
  observacion_contabilidad: string | null;

  usuario_revision_id: number | null;
  fecha_revision: string | null;
}
