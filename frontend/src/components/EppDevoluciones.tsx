import { useEffect, useRef, useState } from 'react';
import { mensajeApi } from '../api/client';
import { listarTrabajadoresHse } from '../api/personalHse';
import type { TrabajadorHse } from '../api/personalHse';
import { consultarRetornosEpp, registrarRetornoEpp, inspeccionarRetornoEpp, guardarReglaRetornoEpp, anularRetornoEpp, reincorporarRetornoEpp, anularReintegroEpp } from '../api/devolucionesEpp';
import type { ConsultaRetornosEpp, FuenteRetornoEpp, RetornoEpp, ReintegroEpp } from '../api/devolucionesEpp';
import { ErpDataTable, ErpPagination } from './erp/ErpDataTable';
import { ErpState, ErpStatusBadge } from './erp/ErpFeedback';
import { ErpField, ErpFormActions, ErpFormSection } from './erp/ErpForm';
import { ErpTaskDialog } from './erp/ErpTaskDialog';
import { formatearCantidad, esUnidadEntera } from '../utils/cantidades';
type Tarea={tipo:'registrar'|'regla';fuente:FuenteRetornoEpp}|{tipo:'inspeccionar'|'anular'|'reincorporar';retorno:RetornoEpp}|{tipo:'anular_reintegro';retorno:RetornoEpp;ingreso:ReintegroEpp};
const hoy=()=>new Date(Date.now()-new Date().getTimezoneOffset()*60000).toISOString().slice(0,10);

export function EppDevoluciones({onBusy,onDirty}:{onBusy:(value:boolean)=>void;onDirty:(value:boolean)=>void}) {
  const [personas,setPersonas]=useState<TrabajadorHse[]>([]),[trabajador,setTrabajador]=useState('');
  const [datos,setDatos]=useState<ConsultaRetornosEpp|null>(null),[page,setPage]=useState(1),[sourcePage,setSourcePage]=useState(1);
  const [error,setError]=useState(''),[mensaje,setMensaje]=useState(''),[loading,setLoading]=useState(false),[tarea,setTarea]=useState<Tarea|null>(null);
  useEffect(()=>{let active=true;listarTrabajadoresHse().then(x=>{if(active)setPersonas(x)}).catch(e=>{if(active)setError(mensajeApi(e))});return()=>{active=false}},[]);
  useEffect(()=>{let active=true;if(!trabajador)return;setLoading(true);setError('');consultarRetornosEpp(Number(trabajador),page,sourcePage).then(x=>{if(active)setDatos(x)}).catch(e=>{if(active){setDatos(null);setError(mensajeApi(e))}}).finally(()=>{if(active)setLoading(false)});return()=>{active=false}},[trabajador,page,sourcePage]);
  async function actualizar(texto:string){setTarea(null);onDirty(false);setMensaje(texto);setLoading(true);try{setDatos(await consultarRetornosEpp(Number(trabajador),page,sourcePage))}catch(e){setError(`Operación registrada. No se pudo actualizar el historial: ${mensajeApi(e)}`)}finally{setLoading(false)}}
  return <section className="erp-page">
    <ErpFormSection title="Devoluciones por trabajador" description="Lo recibido queda en custodia, fuera del stock disponible, hasta inspección y autorización de reincorporación.">
      <ErpField label="Trabajador"><select value={trabajador} disabled={loading||!!tarea} onChange={e=>{setTrabajador(e.target.value);setPage(1);setSourcePage(1);setDatos(null);setMensaje('')}}><option value="">Selecciona un trabajador</option>{personas.map(p=><option key={p.id} value={p.id}>{p.nombre_completo}{p.documento?` · ${p.documento}`:''}{!p.activo?' · Inactivo':''}</option>)}</select></ErpField>
    </ErpFormSection>
    {error&&<ErpState kind="error" title="No se pudo completar la consulta" description={error}/>}
    {mensaje&&<p role="status">{mensaje}</p>}
    {loading&&<ErpState kind="loading" title="Consultando trazabilidad EPP…"/>}
    {datos&&!loading&&<>
      <ErpDataTable paginado={false} rows={datos.fuentes} rowKey={f=>`${f.entrega_detalle_id}:${f.consumo_fifo_id}`} caption="Entregas y lotes originales del trabajador" mobileActionKey="acciones" mobileSummary={f=><><strong>{f.codigo} · {f.descripcion}</strong><span>{f.documento} · Entregado: {formatearCantidad(f.cantidad_entregada)} · Devuelto: {formatearCantidad(f.cantidad_devuelta)} {f.unidad}</span><span>Saldo del lote: {formatearCantidad(f.saldo_lote)}</span></>} columns={[
        {key:'producto',label:'Producto / entrega',render:f=><>{f.codigo} · {f.descripcion}<br/>{f.documento} · {f.fecha}</>},
        {key:'cantidades',label:'Entregado / devuelto',render:f=><>{formatearCantidad(f.cantidad_entregada)} / {formatearCantidad(f.cantidad_devuelta)} {f.unidad}</>},
        {key:'lote',label:'Lote original',render:f=><>Lote {f.lote_id} · Saldo {formatearCantidad(f.saldo_lote)}<br/>Costo FIFO original: {f.costo_unitario_fifo}</>},
        {key:'regla',label:'Reutilización',render:f=>f.politica.permitido?'Permitida según condiciones':'Bloqueada'},
        {key:'acciones',label:'Acciones',render:f=><>{datos.capacidades.registrar&&<button type="button" className="erp-button" disabled={Number(f.saldo_lote)<=0} onClick={()=>setTarea({tipo:'registrar',fuente:f})}>Registrar devolución</button>}{datos.capacidades.configurar&&<button type="button" className="erp-button" onClick={()=>setTarea({tipo:'regla',fuente:f})}>Condiciones de reutilización</button>}</>},
      ]}/>
      <ErpPagination page={sourcePage} pages={Math.ceil(datos.total_fuentes/50)} total={datos.total_fuentes} onChange={setSourcePage}/>
      <p role="status">{datos.mensaje_valoracion}</p>
      <ErpDataTable paginado={false} rows={datos.devoluciones} rowKey={d=>d.id} caption="Historial de devoluciones e inspecciones" mobileActionKey="acciones" mobileSummary={d=><><strong>{d.documento} · {d.origen.descripcion}</strong><span>{formatearCantidad(d.cantidad)} {d.origen.unidad} · {d.estado.replaceAll('_',' ')}</span></>} columns={[
        {key:'documento',label:'Devolución',render:d=><>{d.documento}<br/>{d.fecha} · {d.origen.codigo}<br/>{formatearCantidad(d.cantidad)} {d.origen.unidad}</>},
        {key:'estado',label:'Estado',render:d=><ErpStatusBadge tone={d.estado==='APTO'||d.estado==='REINTEGRADO'?'success':d.estado==='NO_APTO'||d.estado==='ANULADO'?'warning':'neutral'}>{d.estado.replaceAll('_',' ')}</ErpStatusBadge>},
        {key:'detalle',label:'Trazabilidad',render:d=><details><summary>Ver recepción e inspección</summary><p>{d.origen.trabajador} · Entrega {d.origen.documento} · Lote {d.origen.lote_id}</p><p>Entregado: {d.origen.cantidad_entregada} · Devuelto antes: {d.origen.cantidad_ya_devuelta}</p><p>Recibido por {d.receptor} · {d.condicion} · {d.motivo}</p><p>Referencia de costo FIFO: {d.origen.costo_unitario_fifo}. No crea existencias al recibir.</p>{d.inspeccion&&<><p>Inspeccionado por {d.inspeccion.inspector} · {d.inspeccion.fecha}: {d.inspeccion.resultado}</p><p>{d.inspeccion.observaciones} · Destino: {d.inspeccion.destino}</p><p>Categoría: {d.inspeccion.politica.condiciones_categoria}<br/>Fabricante: {d.inspeccion.politica.condiciones_fabricante}</p></>}{d.motivo_anulacion&&<p>Motivo de anulación: {d.motivo_anulacion}</p>}</details>},
        {key:'acciones',label:'Acciones',render:d=><>{datos.capacidades.inspeccionar&&d.estado==='PENDIENTE_INSPECCION'&&<button type="button" className="erp-button" onClick={()=>setTarea({tipo:'inspeccionar',retorno:d})}>Registrar inspección</button>}{datos.capacidades.reincorporar&&d.estado==='APTO'&&<button type="button" className="erp-button erp-button-primary" onClick={()=>setTarea({tipo:'reincorporar',retorno:d})}>Autorizar reincorporación</button>}{datos.capacidades.anular&&d.estado!=='ANULADO'&&d.estado!=='REINTEGRADO'&&<button type="button" className="erp-button erp-button-danger" onClick={()=>setTarea({tipo:'anular',retorno:d})}>Anular devolución</button>}{d.reincorporaciones.map(r=><section key={r.id}><p>{r.documento} · {r.estado} · {r.fecha}<br/>Autorizó: {r.aprobado_por}<br/>Cantidad: {r.valoracion.cantidad} · Costo unitario FIFO: {r.valoracion.costo_unitario} · Total: {r.valoracion.costo_total}<br/>Lote recuperado: {r.valoracion.lote_recuperado_id}</p>{datos.capacidades.anular&&r.anulable&&<button type="button" className="erp-button erp-button-danger" onClick={()=>setTarea({tipo:'anular_reintegro',retorno:d,ingreso:r})}>Anular reincorporación</button>}{r.estado==='CONFIRMADO'&&!r.anulable&&<span>Consumido en otra entrega · anulación bloqueada</span>}</section>)}</>},
      ]}/>
      <ErpPagination page={page} pages={Math.ceil(datos.total_devoluciones/50)} total={datos.total_devoluciones} onChange={setPage}/>
    </>}
    {tarea&&<Formulario key={tarea.tipo+('fuente'in tarea ? tarea.fuente.consumo_fifo_id:tarea.retorno.id)} tarea={tarea} onBusy={onBusy} onDirty={onDirty} onClose={()=>{setTarea(null);onDirty(false)}} onSaved={actualizar}/>}
  </section>;
}

function Formulario({tarea,onBusy,onDirty,onClose,onSaved}:{tarea:Tarea;onBusy:(v:boolean)=>void;onDirty:(v:boolean)=>void;onClose:()=>void;onSaved:(text:string)=>Promise<void>}) {
  const [fecha,setFecha]=useState(hoy),[cantidad,setCantidad]=useState(''),[motivo,setMotivo]=useState(''),[condicion,setCondicion]=useState('USADO'),[resultado,setResultado]=useState('NO_APTO'),[destino,setDestino]=useState('');
  const regla=tarea.tipo==='regla'?tarea.fuente.politica:null;
  const [permitido,setPermitido]=useState(regla?.permitido??false),[categoria,setCategoria]=useState(regla?.condiciones_categoria??''),[fabricante,setFabricante]=useState(regla?.condiciones_fabricante??'');
  const [dirty,setDirty]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');const [clave]=useState(()=>crypto.randomUUID());const lock=useRef(false);
  useEffect(()=>{onDirty(dirty)},[dirty,onDirty]);useEffect(()=>{onBusy(busy)},[busy,onBusy]);useEffect(()=>()=>{onBusy(false);onDirty(false)},[onBusy,onDirty]);
  async function guardar(){if(lock.current)return;lock.current=true;setBusy(true);setError('');try{
    let aviso='Operación EPP registrada con trazabilidad. El stock no se modificó.';
    if(tarea.tipo==='registrar')await registrarRetornoEpp({entrega_detalle_id:tarea.fuente.entrega_detalle_id,consumo_fifo_id:tarea.fuente.consumo_fifo_id,cantidad,fecha,motivo,condicion,clave});
    else if(tarea.tipo==='regla')await guardarReglaRetornoEpp(tarea.fuente.producto_epp_id,{permitido,condiciones_categoria:categoria,condiciones_fabricante:fabricante});
    else if(tarea.tipo==='inspeccionar')await inspeccionarRetornoEpp(tarea.retorno.id,{fecha,resultado,observaciones:motivo,destino});
    else if(tarea.tipo==='anular')await anularRetornoEpp(tarea.retorno.id,motivo);
    else if(tarea.tipo==='reincorporar'){const r=await reincorporarRetornoEpp(tarea.retorno.id,{fecha,clave,observacion:motivo});aviso=r.estado==='REINTEGRADO'?'Reincorporación autorizada: stock y lote recuperado registrados al costo FIFO original.':'Este envío ya fue procesado. Consulta su historial; no se generó otro ingreso.';}
    else if(tarea.tipo==='anular_reintegro'){await anularReintegroEpp(tarea.ingreso.movimiento_id,motivo);aviso='Reincorporación anulada: stock revertido y EPP en custodia APTO.';}
    setDirty(false);await onSaved(aviso);
  }catch(e){setError(mensajeApi(e))}finally{setBusy(false);lock.current=false}}
  const titulo={registrar:'Recibir devolución EPP',regla:'Condiciones de reutilización EPP',inspeccionar:'Inspeccionar devolución EPP',anular:'Anular devolución EPP',reincorporar:'Autorizar reincorporación EPP',anular_reintegro:'Anular reincorporación EPP'}[tarea.tipo];
  return <ErpTaskDialog title={titulo} description="Se conservan la entrega, los consumos FIFO y sus costos históricos." busy={busy} dirty={dirty} onClose={onClose}>
    {error&&<ErpState kind="error" title="No se pudo registrar la operación" description={error}/>}
    <form onSubmit={e=>{e.preventDefault();void guardar()}} onChange={()=>setDirty(true)}><fieldset disabled={busy}><legend className="sr-only">{titulo}</legend>
    {'fuente'in tarea&&<p>{tarea.fuente.documento} · {tarea.fuente.descripcion} · Lote {tarea.fuente.lote_id}</p>}
    {'retorno'in tarea&&<p>{tarea.retorno.documento} · {tarea.retorno.origen.descripcion} · {tarea.retorno.cantidad} {tarea.retorno.origen.unidad}</p>}
    {tarea.tipo==='regla'?<><label><input type="checkbox" checked={permitido} onChange={e=>setPermitido(e.target.checked)}/> Categoría y fabricante permiten reutilización bajo estas condiciones</label><ErpField label="Condiciones y referencia de la categoría" required><textarea required minLength={3} maxLength={2000} value={categoria} onChange={e=>setCategoria(e.target.value)}/></ErpField><ErpField label="Condiciones y referencia del fabricante" required><textarea required minLength={3} maxLength={2000} value={fabricante} onChange={e=>setFabricante(e.target.value)}/></ErpField></>:
    <>{tarea.tipo!=='anular'&&tarea.tipo!=='anular_reintegro'&&<ErpField label="Fecha" required><input type="date" required max={hoy()} min={tarea.tipo==='reincorporar'?tarea.retorno.inspeccion?.fecha:undefined} value={fecha} onChange={e=>setFecha(e.target.value)}/></ErpField>}
      {tarea.tipo==='reincorporar'&&<><p>Se ingresarán {tarea.retorno.cantidad} {tarea.retorno.origen.unidad} al almacén EPP configurado, en un lote nuevo.</p><p>Costo unitario FIFO original: {tarea.retorno.origen.costo_unitario_fifo}. Se conservarán los lotes y consumos históricos.</p><p>Inspección APTO: {tarea.retorno.inspeccion?.fecha} · {tarea.retorno.inspeccion?.inspector}</p><p>Categoría: {tarea.retorno.politica_actual.condiciones_categoria}<br/>Fabricante: {tarea.retorno.politica_actual.condiciones_fabricante}</p></>}
      {tarea.tipo==='registrar'&&<><p>Entregado: {tarea.fuente.cantidad_entregada} · Ya devuelto: {tarea.fuente.cantidad_devuelta} · Saldo del lote: {tarea.fuente.saldo_lote}</p><ErpField label="Cantidad devuelta ahora" required><input type="number" required min={esUnidadEntera(tarea.fuente.unidad)?1:0.01} step={esUnidadEntera(tarea.fuente.unidad)?1:0.01} max={Number(tarea.fuente.saldo_lote)} value={cantidad} onChange={e=>setCantidad(e.target.value)}/></ErpField><ErpField label="Estado físico" required><select value={condicion} onChange={e=>setCondicion(e.target.value)}><option value="BUENO">Bueno</option><option value="USADO">Usado</option><option value="DANADO">Dañado</option><option value="INUTILIZABLE">Inutilizable</option></select></ErpField></>}
      {tarea.tipo==='inspeccionar'&&<><ErpField label="Resultado de inspección" required><select value={resultado} onChange={e=>setResultado(e.target.value)}><option value="NO_APTO">No apto</option><option value="APTO" disabled={!tarea.retorno.politica_actual.permitido||['DANADO','INUTILIZABLE'].includes(tarea.retorno.condicion)}>Apto para reutilización</option></select></ErpField><p>Categoría: {tarea.retorno.politica_actual.condiciones_categoria||'Sin condiciones aprobadas'}<br/>Fabricante: {tarea.retorno.politica_actual.condiciones_fabricante||'Sin condiciones aprobadas'}</p><ErpField label="Destino físico del EPP" required><input required minLength={3} maxLength={2000} value={destino} onChange={e=>setDestino(e.target.value)}/></ErpField></>}
      <ErpField label={tarea.tipo==='inspeccionar'?'Resultado y observaciones de inspección':tarea.tipo==='anular'||tarea.tipo==='anular_reintegro'?'Motivo de anulación':tarea.tipo==='reincorporar'?'Observación de aprobación (opcional)':'Motivo de devolución'} required={tarea.tipo!=='reincorporar'}><textarea required={tarea.tipo!=='reincorporar'} minLength={tarea.tipo==='reincorporar'?undefined:3} maxLength={2000} value={motivo} onChange={e=>setMotivo(e.target.value)}/></ErpField>
      {tarea.tipo==='anular'&&<p>Se anulará el registro de custodia. Se conserva su historial; no se restaura ni descuenta stock.</p>}{tarea.tipo==='anular_reintegro'&&<p>Se revertirá el ingreso {tarea.ingreso.documento} y el artículo volverá a custodia APTO. Solo se permite si el lote recuperado no tiene consumos posteriores.</p>}
    </>}
    <ErpFormActions><button type="submit" className={`erp-button ${tarea.tipo==='anular'||tarea.tipo==='anular_reintegro'?'erp-button-danger':'erp-button-primary'}`}>{busy?'Registrando…':tarea.tipo==='anular'||tarea.tipo==='anular_reintegro'?'Confirmar anulación':tarea.tipo==='reincorporar'?'Autorizar y reincorporar':'Guardar'}</button></ErpFormActions>
    </fieldset></form>
  </ErpTaskDialog>;
}
