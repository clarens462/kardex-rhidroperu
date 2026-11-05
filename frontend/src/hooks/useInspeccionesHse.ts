import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { listarActivosHse } from '../api/activosHse';
import type { ActivoHse } from '../api/activosHse';
import { historialInspeccionesHse, obtenerInspeccionHse } from '../api/inspeccionesHse';
import type { HistorialInspeccionesHse, InspeccionHse } from '../api/inspeccionesHse';
import { mensajeApi } from '../api/client';

interface Carga<T> {key:string;data:T|null;error:string}
const inicial=<T,>():Carga<T>=>({key:'',data:null,error:''});
const idValido=(valor:string|null)=>valor&&/^\d+$/.test(valor)&&Number.isSafeInteger(Number(valor))&&Number(valor)>0 ? Number(valor) : null;

/** One real selector/history/detail pipeline reused by inspections and replenishment. */
export function useInspeccionesHse(){
  const [params,setParams]=useSearchParams();
  const [version,setVersion]=useState(0);
  const [activos,setActivos]=useState<Carga<ActivoHse[]>>(inicial);
  const [history,setHistory]=useState<Carga<HistorialInspeccionesHse>>(inicial);
  const [detail,setDetail]=useState<Carga<InspeccionHse>>(inicial);
  const inspeccionId=idValido(params.get('inspeccion'));
  const activoParam=idValido(params.get('activo'));
  const detailKey=`${inspeccionId}:${version}`;
  const recibida=detail.key===detailKey ? detail.data : null;
  const contextoInvalido=activoParam!==null&&recibida!==null&&recibida.activo_hse_id!==activoParam;
  const inspeccion=contextoInvalido ? null : recibida;
  const activoId=activoParam??inspeccion?.activo_hse_id??null;
  const activosKey=String(version);
  const historyKey=`${activoId}:${version}`;
  useEffect(()=>{
    let vigente=true;
    void listarActivosHse().then(data=>{if(vigente)setActivos({key:activosKey,data,error:''});}).catch(e=>{if(vigente)setActivos({key:activosKey,data:null,error:mensajeApi(e)});});
    return()=>{vigente=false;};
  },[activosKey]);
  useEffect(()=>{
    if(activoId===null)return;
    let vigente=true;
    void historialInspeccionesHse(activoId).then(data=>{if(vigente)setHistory({key:historyKey,data,error:''});}).catch(e=>{if(vigente)setHistory({key:historyKey,data:null,error:mensajeApi(e)});});
    return()=>{vigente=false;};
  },[activoId,historyKey]);
  useEffect(()=>{
    if(inspeccionId===null)return;
    let vigente=true;
    void obtenerInspeccionHse(inspeccionId).then(data=>{if(vigente)setDetail({key:detailKey,data,error:''});}).catch(e=>{if(vigente)setDetail({key:detailKey,data:null,error:mensajeApi(e)});});
    return()=>{vigente=false;};
  },[inspeccionId,detailKey]);
  function cambiarActivo(id:number|null){setParams(actual=>{const next=new URLSearchParams(actual);next.delete('inspeccion');if(id===null)next.delete('activo');else next.set('activo',String(id));return next;});}
  function cambiarInspeccion(id:number,assetId?:number){setParams(actual=>{const next=new URLSearchParams(actual);next.set('inspeccion',String(id));if(assetId!==undefined)next.set('activo',String(assetId));return next;});}
  return {activos:activos.key===activosKey ? activos.data??[] : [],activoId,activo:activos.data?.find(item=>item.id===activoId)??null,inspeccionId,inspeccion,
    historial:history.key===historyKey ? history.data : null,cargandoActivos:activos.key!==activosKey,cargandoHistorial:activoId!==null&&history.key!==historyKey,cargandoDetalle:inspeccionId!==null&&detail.key!==detailKey,
    errorActivos:activos.key===activosKey ? activos.error : '',errorHistorial:history.key===historyKey ? history.error : '',errorDetalle:contextoInvalido ? 'La inspección no corresponde al activo seleccionado. Revisa el historial de este activo.' : detail.key===detailKey ? detail.error : '',
    cambiarActivo,cambiarInspeccion,actualizar:()=>setVersion(value=>value+1)};
}
