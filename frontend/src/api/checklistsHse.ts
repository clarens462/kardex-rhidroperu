import { api } from './client';

export const controlesChecklistHse:Record<string,string>={CUMPLIMIENTO:'Cumplimiento',CANTIDAD:'Cantidad',ESTADO:'Estado',VENCIMIENTO:'Vencimiento',TEXTO:'Texto'};
export interface ChecklistItemDatos {
  codigo:string;descripcion:string;tipo_control:string;producto_id:number|null;cantidad_requerida:number|null;unidad:string|null;
  orden:number;obligatorio:boolean;permite_reposicion:boolean;observacion:string|null;
}
export interface ChecklistItemHse extends ChecklistItemDatos {id:number;producto_codigo:string|null;producto_descripcion:string|null;activo:boolean}
export interface ChecklistDatos {nombre:string;vigencia_desde:string|null;vigencia_hasta:string|null;observacion:string|null;activo:boolean}
export interface ChecklistHse extends ChecklistDatos {
  id:number;codigo:string;tipo_activo:string;version:number;utilizado_en_inspecciones:boolean;total_items:number;total_items_activos:number;items:ChecklistItemHse[];
}
export async function listarChecklistsHse(){return (await api.get<ChecklistHse[]>('/api/hse/checklists',{params:{solo_activos:false}})).data;}
export async function obtenerChecklistHse(id:number){return (await api.get<ChecklistHse>(`/api/hse/checklists/${id}`)).data;}
export async function crearChecklistHse(datos:ChecklistDatos&{codigo:string;tipo_activo:string;version:number|null;items:ChecklistItemDatos[]}){return (await api.post<ChecklistHse>('/api/hse/checklists',datos)).data;}
export async function editarChecklistHse(id:number,datos:Partial<ChecklistDatos>){return (await api.patch<ChecklistHse>(`/api/hse/checklists/${id}`,datos)).data;}
export async function agregarItemChecklistHse(id:number,datos:ChecklistItemDatos){return (await api.post<ChecklistHse>(`/api/hse/checklists/${id}/items`,datos)).data;}
export async function editarItemChecklistHse(id:number,datos:Partial<Omit<ChecklistItemDatos,'codigo'>>&{activo?:boolean}){return (await api.patch<ChecklistHse>(`/api/hse/checklists/items/${id}`,datos)).data;}
