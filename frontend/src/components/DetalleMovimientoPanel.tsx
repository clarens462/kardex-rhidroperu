import { useEffect, useRef, useState } from 'react';
import { obtenerMovimiento } from '../api/movimientos';
import { mensajeApi } from '../api/client';
import type { MovimientoCompleto } from '../types/movimiento';
import { ErpDataTable } from './erp/ErpDataTable';
import { ErpPageHeader, ErpState, ErpStatusBadge } from './erp/ErpFeedback';

const numero=(value:number|string|null)=>value===null?'—':Number(value).toLocaleString('es-PE',{maximumFractionDigits:4});

/** Read-only traceability: quantities, lots and FIFO costs come from the server. */
export function DetalleMovimientoPanel({id,version,onClose}:{id:number;version:number;onClose:()=>void}){
  const [respuesta,setRespuesta]=useState<{key:string;data:MovimientoCompleto|null;error:string}>({key:'',data:null,error:''});
  const [retry,setRetry]=useState(0);
  const root=useRef<HTMLElement>(null);
  const key=JSON.stringify([id,version,retry]);
  const data=respuesta.key===key ? respuesta.data : null;
  useEffect(()=>{root.current?.focus();},[id]);
  useEffect(()=>{
    let activo=true;const controller=new AbortController();
    void obtenerMovimiento(id,controller.signal).then(data=>{if(activo)setRespuesta({key,data,error:''});}).catch(e=>{if(activo)setRespuesta({key,data:null,error:mensajeApi(e,'No se pudo cargar el detalle del movimiento.')});});
    return()=>{activo=false;controller.abort();};
  },[id,key]);
  return <section ref={root} tabIndex={-1} className="erp-card movimientos-detalle" aria-label={`Detalle del movimiento #${id}`}>
    <ErpPageHeader level={2} title={`Detalle del movimiento #${id}`} description="Expediente completo, lotes generados y trazabilidad FIFO." actions={<button className="erp-button" type="button" onClick={onClose}>Cerrar detalle</button>}/>
    {respuesta.key!==key?<ErpState kind="loading" title="Cargando detalle…"/>:respuesta.error?<ErpState kind="error" title="Detalle no disponible" description={respuesta.error} onRetry={()=>setRetry(v=>v+1)}/>:data&&<>
      <p><ErpStatusBadge tone={data.estado==='CONFIRMADO'?'success':'neutral'}>{data.estado}</ErpStatusBadge> · {data.fecha} · {data.tipo} · {data.origen}</p>
      <dl className="movimientos-revision"><dt>Documento</dt><dd>{[data.tipo_documento,data.numero_documento].filter(Boolean).join(' ')||'Sin documento'}</dd><dt>Proyecto / proveedor</dt><dd>{data.proyecto||data.proveedor||'—'}</dd><dt>Registrado por</dt><dd>{data.usuario_nombre||data.usuario||data.usuario_legacy||'Sin usuario registrado'} · {data.usuario_rol||'Histórico'}</dd><dt>Motivo</dt><dd>{data.motivo||'Sin motivo registrado'}</dd><dt>Observación</dt><dd>{data.observacion||'Sin observación registrada'}</dd><dt>Productos / costo total</dt><dd>{data.productos} · {numero(data.costo_total)}</dd></dl>
      <ErpDataTable rows={data.detalles} rowKey={d=>d.id} caption="Todos los detalles del movimiento" columns={[
        {key:'producto',label:'Producto',render:d=><><strong>{d.codigo}</strong><span>{d.descripcion}</span><small>{d.marca||'Sin marca'}</small></>},
        {key:'cantidad',label:'Cantidad',render:d=>`${numero(d.cantidad)} ${d.unidad}`},
        {key:'unitario',label:'Costo unitario',render:d=>numero(d.costo_unitario)},{key:'total',label:'Costo total',render:d=>numero(d.costo_total)},
        {key:'metodo',label:'Valorización',render:d=>d.metodo_valorizacion||'—'},
        {key:'fifo',label:'Consumos FIFO',render:d=>d.fifo.length ? d.fifo.map(f=><div key={f.consumo_id}>Lote #{f.lote_id} · {f.fecha_entrada} · {f.tipo_entrada}<br/>{numero(f.cantidad_consumida)} {d.unidad} · Costo unitario {numero(f.costo_unitario_real)} · Total {numero(f.costo_total_real)} · {f.metodo}{f.documento_lote&&<small>{f.documento_lote}</small>}</div>):'Sin consumos FIFO'},
        {key:'lotes',label:'Lotes generados',render:d=>d.lotes_generados.length ? d.lotes_generados.map(l=><div key={l.lote_id}>Lote #{l.lote_id} · {l.fecha_entrada} · {l.tipo_entrada}<br/>Inicial {numero(l.cantidad_inicial)} {d.unidad} · Disponible {numero(l.cantidad_disponible)} {d.unidad} · Costo unitario {numero(l.costo_unitario)}</div>):'Sin lotes generados'},
      ]}/>
    </>}
  </section>;
}
