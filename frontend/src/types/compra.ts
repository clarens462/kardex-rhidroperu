import type {
  OperacionPendienteInventarioRespuesta,
} from "./inventarioFisico";
import type { CategoriaProveedor } from './proveedorOferta';

export interface CompraProveedor {
  id: number;
  razon_social: string;
  categorias_oferta?: CategoriaProveedor[];
  detalle_oferta?: string | null;
}

export interface CompraProducto {
  id: number;
  codigo: string;
  descripcion: string;
  marca: string | null;
  unidad: string;
}

export interface CompraAlmacen {
  id: number;
  codigo: string;
  nombre: string;
}

export interface CompraDetalleCrear {
  producto_id: number;
  cantidad: number;
  costo_unitario: number;
}



export interface CompraProveedorCrear {
  razon_social: string;
  ruc?: string | null;
  categorias_oferta?: CategoriaProveedor[];
  detalle_oferta?: string | null;
}

export interface CompraProductoCrear {
  codigo: string;
  descripcion: string;
  marca?: string | null;
  unidad: string;
}

export interface CompraCrear {
  fecha: string;
  proveedor_id: number;
  almacen_codigo: string;

  documento_pendiente: boolean;

  tipo_documento: string | null;
  numero_documento: string | null;

  motivo_factura_pendiente?: string | null;
  observacion?: string | null;

  detalles: CompraDetalleCrear[];
}

export interface CompraDetalleRespuesta {
  detalle_id: number;
  lote_id: number;

  producto_id: number;
  codigo: string;
  descripcion: string;
  unidad: string;

  cantidad: string | number;
  costo_unitario: string | number;
  costo_total: string | number;

  stock_anterior: string | number;
  stock_nuevo: string | number;
}

export interface CompraRespuesta {
  movimiento_id: number;
  fecha: string;

  tipo: string;
  proveedor_id: number;

  almacen_id: number;
  almacen_codigo: string;

  documento_pendiente: boolean;

  tipo_documento: string | null;
  numero_documento: string | null;

  expediente_compra_id: number;
  estado_documental: string;

  total_productos: number;
  cantidad_total: string | number;
  costo_total: string | number;

  detalles: CompraDetalleRespuesta[];
}



export interface CompraHistorialItem {
  id: number;

  fecha: string;

  proveedor_id: number | null;
  proveedor: string | null;

  tipo_documento: string | null;
  numero_documento: string | null;

  estado: string;

  total_productos: number;
  cantidad_total: string | number;
  costo_total: string | number;
}


export interface CompraHistorialFiltros {
  buscar?: string; fecha_desde?: string; fecha_hasta?: string; proveedor_id?: string; estado?: string;
}
export interface CompraHistorialDetalle {
  id: number; fecha: string; proveedor: string | null; tipo_documento: string | null;
  numero_documento: string | null; estado: string; almacen_codigo: string; almacen: string;
  observacion: string | null; costo_total: string | number;
  detalles: { id: number; codigo: string; descripcion: string; unidad: string;
    cantidad: string | number; costo_unitario: string | number | null; subtotal: string | number | null }[];
}
export interface CompraHistorialListado {
  estados_disponibles?: string[];
  proveedores_disponibles?: CompraProveedor[];
  total: number;

  pagina: number;
  limite: number;
  total_paginas: number;

  items: CompraHistorialItem[];
}


export type CompraRegistroRespuesta =
  | CompraRespuesta
  | OperacionPendienteInventarioRespuesta;
