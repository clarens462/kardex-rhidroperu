import { api } from './client';
import axios from 'axios';

export interface EvidenciaMaar {id:number;maar_id:number;seguimiento_id:number|null;seguimiento_tipo:string|null;tipo_evidencia:string;nombre_original:string;mime_type:string;tamano_bytes:number;sha256:string;usuario_id:number|null;usuario_subida:string|null;creado_en:string}
export interface EvidenciasMaar {maar_id:number;maar_codigo:string;total_evidencias:number;evidencias:EvidenciaMaar[]}
export async function listarEvidenciasMaar(id:number){return (await api.get<EvidenciasMaar>(`/api/hse/maar/${id}/evidencias`)).data;}
export async function subirEvidenciaMaar(id:number,tipo:string,seguimiento:number|null,archivo:File,onProgress:(value:number|null)=>void){
  const body=new FormData();body.append('tipo_evidencia',tipo);body.append('archivo',archivo);if(seguimiento!==null)body.append('seguimiento_id',String(seguimiento));
  return (await api.post<EvidenciaMaar>(`/api/hse/maar/${id}/evidencias`,body,{headers:{'Content-Type':'multipart/form-data'},onUploadProgress:event=>onProgress(event.total ? Math.min(100,Math.round(event.loaded/event.total*100)) : null)})).data;
}
export async function archivoEvidenciaMaar(maarId:number,evidenciaId:number,descargar=false){
  try{return (await api.get<Blob>(`/api/hse/maar/${maarId}/evidencias/${evidenciaId}/archivo`,{params:{descargar},responseType:'blob'})).data;}
  catch(error){
    if(axios.isAxiosError(error)&&error.response?.data instanceof Blob){
      try{const body:unknown=JSON.parse(await error.response.data.text());if(body&&typeof body==='object'&&'detail' in body)error.response.data=body;}catch{/* Preserve the original HTTP error if its body is not JSON. */}
    }
    throw error;
  }
}
