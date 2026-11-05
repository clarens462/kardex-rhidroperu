import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
import { listarAuditoria } from '../api/auditoria';
import type { AuditoriaListado } from '../api/auditoria';
import { mensajeApi } from '../api/client';
import { ErpField, ErpFormActions } from '../components/erp/ErpForm';
import { ErpPagination } from '../components/erp/ErpDataTable';
import { ErpPageHeader, ErpState } from '../components/erp/ErpFeedback';
import './AuditoriaPage.css';

export function AuditoriaPage(){
  const [params,setParams]=useSearchParams();
  const [version,setVersion]=useState(0),[errorFiltro,setErrorFiltro]=useState('');
  const [respuesta,setRespuesta]=useState<{key:string;data:AuditoriaListado|null;error:string}>({key:'',data:null,error:''});
  const errorRef=useRef<HTMLDivElement>(null);
  const query=params.toString(),key=JSON.stringify([query,version]);
  const cargando=respuesta.key!==key;
  const data=cargando ? null : respuesta.data;
  useEffect(()=>{
    let activo=true;const controller=new AbortController();
    const values=new URLSearchParams(query);values.set('limite','25');
    void listarAuditoria(values,controller.signal).then(data=>{if(activo)setRespuesta({key,data,error:''});}).catch(e=>{if(activo)setRespuesta({key,data:null,error:mensajeApi(e,'No se pudieron consultar los eventos de auditoría.')});});
    return()=>{activo=false;controller.abort();};
  },[query,key]);
  useEffect(()=>{if(errorFiltro)errorRef.current?.focus();},[errorFiltro]);
  function filtrar(event:FormEvent<HTMLFormElement>){
    event.preventDefault();const values=new FormData(event.currentTarget),next=new URLSearchParams();
    const desde=String(values.get('fecha_desde')||''),hasta=String(values.get('fecha_hasta')||'');
    if(desde&&hasta&&desde>hasta){setErrorFiltro('La fecha inicial no puede ser posterior a la fecha final.');return;}
    for(const name of ['buscar','accion','entidad','usuario_id','fecha_desde','fecha_hasta']){const value=String(values.get(name)||'').trim();if(value)next.set(name,value);}
    setErrorFiltro('');setParams(next);if(next.toString()===query)setVersion(v=>v+1);
  }
  function pagina(value:number){const next=new URLSearchParams(params);if(value===1)next.delete('pagina');else next.set('pagina',String(value));setParams(next);}
  return <section className="auditoria-page">
    <ErpPageHeader title="Auditoría" description="Consulta de acciones y eventos visibles para tu sesión y empresa." actions={<button type="button" className="erp-button" disabled={cargando} onClick={()=>setVersion(v=>v+1)}>Actualizar auditoría</button>}/>
    <form key={query} className="erp-filter-bar auditoria-filtros" onSubmit={filtrar}>
      <ErpField label="Buscar eventos"><input type="search" name="buscar" maxLength={100} defaultValue={params.get('buscar')||''} placeholder="Acción, entidad, detalle o usuario"/></ErpField>
      <ErpField label="Acción exacta" hint="Ej. CREAR_PRODUCTO"><input name="accion" maxLength={60} defaultValue={params.get('accion')||''}/></ErpField>
      <ErpField label="Entidad exacta" hint="Ej. MOVIMIENTO"><input name="entidad" maxLength={60} defaultValue={params.get('entidad')||''}/></ErpField>
      <ErpField label="ID de usuario" hint="Opcional. ID consultable en Administración."><input type="number" name="usuario_id" min={1} step={1} defaultValue={params.get('usuario_id')||''}/></ErpField>
      <ErpField label="Desde"><input type="date" name="fecha_desde" defaultValue={params.get('fecha_desde')||''}/></ErpField>
      <ErpField label="Hasta"><input type="date" name="fecha_hasta" defaultValue={params.get('fecha_hasta')||''}/></ErpField>
      <ErpFormActions><button type="submit" className="erp-button erp-button-primary">Aplicar filtros</button><button type="button" className="erp-button" onClick={()=>{setParams({});setErrorFiltro('');setVersion(v=>v+1);}}>Limpiar filtros</button></ErpFormActions>
    </form>
    {errorFiltro&&<div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="Revisa los filtros" description={errorFiltro}/></div>}
    {cargando?<ErpState kind="loading" title="Consultando auditoría…"/>:respuesta.error?<ErpState kind="error" title="Auditoría no disponible" description={respuesta.error} onRetry={()=>setVersion(v=>v+1)}/>:data&&<section className="erp-card auditoria-resultados">
      {data.items.length===0?<ErpState kind="empty" title="Sin eventos" description="No hay eventos visibles que coincidan con los filtros de esta página."/>:<div className="erp-table-scroll" role="region" aria-label="Eventos de auditoría" tabIndex={0}><table className="erp-table"><caption>Auditoría · Una fila por evento</caption><thead><tr>{['Fecha y hora','Usuario','Acción','Entidad','Referencia','Detalle'].map(label=><th scope="col" key={label}>{label}</th>)}</tr></thead><tbody>{data.items.map(item=><tr key={item.id}>
        <td><time dateTime={item.fecha_hora}>{new Date(item.fecha_hora).toLocaleString('es-PE')}</time><small>Evento #{item.id}</small></td>
        <td>{item.usuario_nombre||item.usuario||'Sin usuario disponible'}<small>{item.usuario||''}{item.usuario_id!==null?` · ID ${item.usuario_id}`:''}</small></td>
        <td>{item.accion}</td><td>{item.entidad}</td><td>{item.entidad_id===null?'Sin referencia':`#${item.entidad_id}`}</td>
        <td>{item.detalle?<details><summary>Ver detalle del evento #{item.id}</summary><pre>{item.detalle}</pre></details>:'Sin detalle registrado'}</td>
      </tr>)}</tbody></table></div>}
      <ErpPagination page={data.pagina} pages={data.total_paginas} total={data.total} disabled={cargando} onChange={pagina}/>
    </section>}
  </section>;
}
