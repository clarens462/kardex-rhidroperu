import { api } from './client';
import { compartirLectura } from './lecturasSesion';

export interface CatalogosIniciales {
  unidades: string[];
  almacenes: Array<{id:number;codigo:string;nombre:string;apertura:boolean;disponible:boolean}>;
  gestionar_unidades: boolean;
  crear_productos: boolean;
}
export interface ErrorFila {hoja:string;fila:number;mensaje:string;campo?:string;correccion?:string}
export interface ProductoInicial {fila:number;codigo:string;descripcion:string;unidad:string;marca:string|null;accion:string;codigo_generado?:boolean}
export interface ExistenciaInicial {fila:number;codigo:string;unidad:string;almacen_id:number;almacen_codigo:string;cantidad:string;costo_unitario:string;fecha:string;valor:string}
export interface ResultadoInicial {fila:number;id?:number;codigo:string;accion?:string;almacen_codigo?:string;movimiento_id?:number;lote_id?:number;cantidad?:string;valor?:string}
export interface LoteInicial {
  contexto_almacen?: {id:number;codigo:string;nombre:string}|null;
  id:string;estado:'VALIDADO'|'PRODUCTOS'|'COMPLETADO';contenido_hash:string;vence_en:string;
  validacion: {productos:ProductoInicial[];existencias:ExistenciaInicial[];errores_productos:ErrorFila[];errores_existencias:ErrorFila[];
    resumen:Array<{almacen_codigo:string;filas:number;valor:string;cantidades:Array<{unidad:string;cantidad:string}>}>}|null;
  productos:ResultadoInicial[];apertura:ResultadoInicial[];
}
const base='/api/onboarding/productos';
export function catalogosIniciales():Promise<CatalogosIniciales>{return compartirLectura(base+'/catalogos', async () => (await api.get(base+'/catalogos')).data);}
export async function aprobarUnidadInicial(codigo:string){await api.post(base+'/unidades',{codigo});}
export async function descargarPlantillaInicial(){
  const response=await api.get(base+'/plantilla',{responseType:'blob'});
  const url=URL.createObjectURL(response.data),anchor=document.createElement('a');
  anchor.href=url;anchor.download='kardex-productos-inventario.xlsx';anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
export async function subirPlantillaInicial(file:File):Promise<LoteInicial>{
  return (await api.post(base+'/lotes',file,{headers:{'Content-Type':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}})).data;
}
export async function consultarLoteInicial(id:string):Promise<LoteInicial>{return (await api.get(base+'/lotes/'+encodeURIComponent(id))).data;}
export async function confirmarProductosIniciales(lote:LoteInicial):Promise<LoteInicial>{
  return (await api.post(base+'/lotes/'+lote.id+'/productos',{confirmar:true,contenido_hash:lote.contenido_hash})).data;
}
export async function confirmarAperturaInicial(lote:LoteInicial,motivo:string,aceptar_costo_cero:boolean):Promise<LoteInicial>{
  return (await api.post(base+'/lotes/'+lote.id+'/apertura',{confirmar:true,contenido_hash:lote.contenido_hash,motivo,aceptar_costo_cero})).data;
}
