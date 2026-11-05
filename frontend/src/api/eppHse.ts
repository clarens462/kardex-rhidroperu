import { api } from './client';
import type { TipoEpp } from './tiposEpp';

export type TipoEppDatos = Omit<TipoEpp,'id'|'activo'>;
export interface ProductoEpp {
  producto_epp_id:number; producto_id:number; codigo:string; descripcion:string; marca:string|null; unidad:string;
  tipo_epp_id:number; tipo_epp_codigo:string; tipo_epp:string; talla:string|null;
  stock_minimo:number|string; stock_actual:number|string; activo:boolean;
}
export interface ProductoEppDatos {
  codigo:string; descripcion:string; marca:string|null; unidad:string; tipo_epp_id:number; talla:string|null; stock_minimo:number;
}
export async function guardarTipoEpp(datos:TipoEppDatos,id?:number,original?:TipoEppDatos) {
  const cambios=original ? Object.fromEntries(Object.entries(datos).filter(([key,value])=>key!=='codigo'&&value!==original[key as keyof TipoEppDatos])) : datos;
  return id===undefined ? (await api.post<TipoEpp>('/api/epp/tipos',datos)).data : (await api.patch<TipoEpp>(`/api/epp/tipos/${id}`,cambios)).data;
}
export async function cambiarEstadoTipoEpp(id:number,activo:boolean) {
  return (await api.patch<TipoEpp>(`/api/epp/tipos/${id}`,{activo})).data;
}
export async function listarProductosEpp(signal?:AbortSignal) {
  return (await api.get<ProductoEpp[]>('/api/epp/productos',{params:{solo_activos:false},signal})).data;
}
export async function guardarProductoEpp(datos:ProductoEppDatos,id?:number,original?:ProductoEppDatos) {
  const cambios=original ? Object.fromEntries(Object.entries(datos).filter(([key,value])=>key!=='codigo'&&value!==original[key as keyof ProductoEppDatos])) : datos;
  return id===undefined ? (await api.post<ProductoEpp>('/api/epp/productos',datos)).data : (await api.patch<ProductoEpp>(`/api/epp/productos/${id}`,cambios)).data;
}
export async function cambiarEstadoProductoEpp(id:number,activo:boolean) {
  return (await api.patch<ProductoEpp>(`/api/epp/productos/${id}`,{activo})).data;
}
export interface VarianteEpp {
  producto_epp_id:number; producto_id:number; codigo:string; descripcion:string; marca:string|null; talla:string|null; unidad:string;
  stock_actual:number|string; stock_reservado:number|string; stock_disponible:number|string; stock_minimo:number|string; bajo_stock_minimo:boolean;
}
export interface DotacionItem {
  tipo_epp_id:number; tipo_epp_codigo:string; tipo_epp:string; categoria:string|null; obligatorio:boolean; cantidad_requerida:number;
  vida_util_valor_matriz:number|null; vida_util_unidad_matriz:string|null; vida_util_valor_general:number|null; vida_util_unidad_general:string|null;
  observacion_matriz:string|null; tiene_entrega_previa:boolean; ultima_entrega_fecha:string|null; ultima_entrega_cantidad:number|string|null;
  ultimo_producto_epp_id:number|null; ultimo_producto:string|null; ultima_talla:string|null; motivo_ultima_entrega:string|null;
  vida_util_valor_ultima_entrega:number|null; vida_util_unidad_ultima_entrega:string|null; proxima_reposicion:string|null; dias_para_reposicion:number|null;
  estado:string; cantidad_por_entregar:number|string; cumple_dotacion:boolean; requiere_atencion:boolean; variantes:VarianteEpp[];
}
export interface DotacionEpp {
  trabajador_id:number; trabajador:string; documento:string|null; cargo_id:number; cargo:string; fecha_referencia:string;
  matriz_epp_id:number; matriz_epp:string; matriz_vigencia_desde:string|null; matriz_vigencia_hasta:string|null;
  total_tipos_requeridos:number; total_cumplidos:number; total_pendientes:number; total_por_vencer:number; total_vencidos:number; dotacion_completa:boolean;
  items:DotacionItem[];
}
export interface HistorialEppDetalle {
  entrega_epp_id:number; entrega_epp_detalle_id:number; movimiento_id:number; fecha:string; proyecto_id:number|null;
  tipo_documento:string|null; numero_documento:string|null; producto_epp_id:number; producto_id:number; codigo:string; descripcion:string;
  talla:string|null; tipo_epp_id:number; tipo_epp:string; cantidad:number|string; motivo_entrega:string; justificacion:string|null;
  vida_util_valor_aplicada:number|null; vida_util_unidad_aplicada:string|null; proxima_reposicion:string|null; costo_unitario:number|string; costo_total:number|string;
}
export interface HistorialEpp {
  trabajador_id:number; trabajador:string; documento:string|null; cargo_id:number|null; total_entregas:number; total_detalles:number; gasto_total:number|string;
  historial:HistorialEppDetalle[];
}
export type MotivoEpp='DOTACION_INICIAL'|'REPOSICION_PROGRAMADA'|'REPOSICION_ANTICIPADA'|'CAMBIO_TALLA'|'PERDIDA'|'DETERIORO'|'OTRO';
export interface EntregaEppDatos {
  fecha:string; trabajador_id:number; proyecto_id:number|null; tipo_documento:string; numero_documento:string|null; observacion:string|null;
  detalles:Array<{producto_epp_id:number;cantidad:number;motivo_entrega:MotivoEpp|null;justificacion:string|null}>;
}
export interface EntregaEppDetalle {
  entrega_epp_detalle_id:number; producto_epp_id:number; codigo:string; descripcion:string; cantidad:number|string;
  motivo_entrega:string; proxima_reposicion:string|null; costo_total:number|string; stock_anterior:number|string; stock_nuevo:number|string;
  fifo:Array<{lote_id:number;fecha_entrada:string;tipo_entrada:string;cantidad_consumida:number|string;costo_unitario_real:number|string;costo_total_real:number|string}>;
}
export interface EntregaEppResultado {
  movimiento_id:number; entrega_epp_id:number; fecha:string; trabajador:string; almacen_codigo:string; numero_documento:string;
  cantidad_total:number|string; costo_total:number|string; detalles:EntregaEppDetalle[];
}
export interface EntregaEppPendiente {id:number;estado:string;inventario_codigo:string;mensaje:string}
export async function consultarDotacionEpp(id:number,signal?:AbortSignal) {
  return (await api.get<DotacionEpp>(`/api/epp/trabajadores/${id}/dotacion`,{signal})).data;
}
export async function consultarHistorialEpp(id:number,signal?:AbortSignal) {
  return (await api.get<HistorialEpp>(`/api/epp/trabajadores/${id}/historial`,{signal})).data;
}
export async function registrarEntregaEpp(datos:EntregaEppDatos) {
  return (await api.post<EntregaEppResultado|EntregaEppPendiente>('/api/epp/entregas',datos)).data;
}
