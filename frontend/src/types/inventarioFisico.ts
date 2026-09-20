export type InventarioEstado =
  | "BORRADOR"
  | "EN_CONTEO"
  | "EN_REVISION"
  | "CERRADO"
  | "CANCELADO";

export type InventarioResultado =
  | "PENDIENTE"
  | "SIN_CAMBIO"
  | "AJUSTE_POSITIVO"
  | "AJUSTE_NEGATIVO";

export interface InventarioResumen {
  total_productos: number;
  pendientes: number;
  contados: number;
  sin_cambio: number;
  ajustes_positivos: number;
  ajustes_negativos: number;
  unidades_sobrantes: number | string;
  unidades_faltantes: number | string;
  operaciones_pendientes: number;
}

export interface InventarioDetalle {
  id: number;
  producto_id: number;
  codigo: string;
  descripcion: string;
  marca: string | null;
  unidad: string;
  stock_sistema: number | string;
  conteo_fisico: number | string | null;
  diferencia: number | string | null;
  resultado: InventarioResultado;
  observacion: string | null;
  contado_por_id: number | null;
  contado_en: string | null;
}

export interface InventarioFisico {
  id: number;
  codigo: string;
  almacen_id: number;
  almacen_codigo: string;
  almacen_nombre: string;
  estado: InventarioEstado;
  fecha_ajuste: string;
  responsable_nombre: string;
  creado_por_id: number;
  iniciado_por_id: number | null;
  cerrado_por_id: number | null;
  iniciado_en: string | null;
  cerrado_en: string | null;
  observacion: string | null;
  movimiento_ajuste_positivo_id: number | null;
  movimiento_ajuste_negativo_id: number | null;
  creado_en: string;
  actualizado_en: string;
  resumen: InventarioResumen;
  detalles: InventarioDetalle[];
}

export interface InventarioListado {
  total: number;
  items: InventarioFisico[];
}

export interface InventarioCrear {
  almacen_codigo: string;
  fecha_ajuste: string;
  responsable_nombre: string;
  observacion?: string | null;
}

export interface InventarioConteoItem {
  detalle_id: number;
  conteo_fisico: number;
  observacion?: string | null;
}

export interface InventarioConteosGuardar {
  detalles: InventarioConteoItem[];
}

export interface InventarioCerrarCrear {
  fecha: string;
}

export interface OperacionPendienteInventarioRespuesta {
  id: number;
  inventario_id: number;
  inventario_codigo: string;
  almacen_id: number;
  almacen_codigo: string;
  tipo: "COMPRA" | "ENTREGA" | "DEVOLUCION";
  estado: "PENDIENTE";
  fecha: string;
  numero_documento: string | null;
  usuario_id: number;
  creado_en: string;
  mensaje: string;
}
