import { useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { mensajeApi } from '../api/client';
import { estadoReposicionHse, registrarReposicionHse } from '../api/reposicionesHse';
import type { EstadoReposicionHse, ReposicionHsePendiente, ReposicionHseResultado } from '../api/reposicionesHse';
import { useInspeccionesHse } from '../hooks/useInspeccionesHse';
import { DetalleInspeccionHse, SelectorInspeccionesHse } from '../components/InspeccionesHseContext';
import { ErpDataTable } from '../components/erp/ErpDataTable';
import { ErpField, ErpFormActions, ErpFormSection } from '../components/erp/ErpForm';
import { ErpPageHeader, ErpState, ErpStatusBadge } from '../components/erp/ErpFeedback';
import { useErpConfirmation } from '../components/erp/useErpConfirmation';
import { cantidadInspeccionHse, costoInspeccionHse, fechaLocalHse, unidadInspeccionHse } from '../utils/inspeccionesHse';
import './ActivosHsePage.css';
import './InspeccionesHsePage.css';

export function ReposicionesHsePage(){
  const ctx=useInspeccionesHse();
  const navigate=useNavigate();
  const [saldo,setSaldo]=useState<EstadoReposicionHse|null>(null);
  const [cantidad,setCantidad]=useState('');
  const [fecha,setFecha]=useState(fechaLocalHse);
  const [observacion,setObservacion]=useState('');
  const [resultado,setResultado]=useState<ReposicionHseResultado|ReposicionHsePendiente|null>(null);
  const [resultadoInspeccion,setResultadoInspeccion]=useState<number|null>(null);
  const [ocupado,setOcupado]=useState(false);
  const [sucio,setSucio]=useState(false);
  const [error,setError]=useState('');
  const errorRef=useRef<HTMLDivElement>(null);
  const lock=useRef(false);
  const {request,dialog}=useErpConfirmation();
  const saldoVisible=saldo!==null&&saldo.inspeccion_id===ctx.inspeccion?.id;
  function fallo(texto:string){setError(texto);window.setTimeout(()=>errorRef.current?.focus(),0);}
  async function permitirCambio(){
    if(sucio&&!await request({title:'Cambiar necesidad de reposición',confirmLabel:'Cambiar y descartar edición',body:<p>Hay una reposición sin registrar. Al cambiar se descartarán sus datos; las operaciones ya registradas se conservan.</p>}))return false;
    setSaldo(null);setCantidad('');setObservacion('');setResultado(null);setError('');setSucio(false);return true;
  }
  async function seleccionar(id:number){
    if(lock.current)return;
    lock.current=true;
    try{
      if(!await permitirCambio())return;
      setOcupado(true);
      setSaldo(await estadoReposicionHse(id));setFecha(fechaLocalHse());
    }catch(e){fallo(mensajeApi(e));}finally{lock.current=false;setOcupado(false);}
  }
  async function guardar(){
    if(lock.current||!saldo||!saldoVisible)return;
    setError('');
    if(!fecha){fallo('Indica la fecha de reposición.');return;}
    if(cantidad&&(!Number.isFinite(Number(cantidad))||Number(cantidad)<=0)){fallo('La cantidad debe ser mayor que cero, o déjala vacía para reponer todo el saldo.');return;}
    lock.current=true;setOcupado(true);
    let registrada=false;
    try{
      const actual=await estadoReposicionHse(saldo.inspeccion_detalle_id);setSaldo(actual);
      if(actual.completa||Number(actual.cantidad_pendiente)<=0){fallo('La necesidad ya fue repuesta. Se actualizó su saldo desde el servidor.');return;}
      if(cantidad&&Number(cantidad)>Number(actual.cantidad_pendiente)){fallo('La cantidad supera el saldo pendiente actualizado. Revisa la reposición.');return;}
      const acepta=await request({title:'Confirmar reposición HSE',confirmLabel:'Registrar reposición',body:<><p>{actual.activo_codigo} · Inspección #{actual.inspeccion_id} · {fecha}.</p><p>{actual.producto_codigo} · {actual.producto_descripcion}: {cantidadInspeccionHse(cantidad||actual.cantidad_pendiente)} {unidadInspeccionHse(actual.unidad)}.</p><p>Saldo actual: {cantidadInspeccionHse(actual.cantidad_pendiente)}. Ya repuesto: {cantidadInspeccionHse(actual.cantidad_repuesta_acumulada)}.</p><p>El servidor validará disponibilidad y calculará la salida, el FIFO y su costo. Si el almacén tiene inventario abierto, puede quedar pendiente. Esta confirmación no crea un ajuste automático.</p></>});
      if(!acepta)return;
      const data=await registrarReposicionHse({inspeccion_detalle_id:actual.inspeccion_detalle_id,fecha,cantidad:cantidad ? Number(cantidad) : null,observacion:observacion.trim()||null});
      registrada=true;setResultado(data);setResultadoInspeccion(actual.inspeccion_id);setCantidad('');setObservacion('');setSucio(false);ctx.actualizar();
      setSaldo(await estadoReposicionHse(actual.inspeccion_detalle_id));
    }catch(e){fallo(registrada?`La operación fue registrada; no se pudo actualizar el saldo: ${mensajeApi(e)}`:mensajeApi(e));}
    finally{lock.current=false;setOcupado(false);}
  }
  return <div className="erp-page reposiciones-hse-page">{dialog}<ErpPageHeader title="Reposiciones HSE" module="HSE" description="Reposiciones totales o parciales según las necesidades de inspección y el saldo del servidor."/>
    {error&&<div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="Revisa la reposición" description={error}/></div>}
    <SelectorInspeccionesHse contexto={ctx} busy={ocupado} beforeChange={permitirCambio}/>
    {ctx.inspeccion&&<><DetalleInspeccionHse inspeccion={ctx.inspeccion} actions={<Link className="erp-button" aria-disabled={ocupado} to={{pathname:'/hse/inspecciones',search:'?'+new URLSearchParams({activo:String(ctx.inspeccion.activo_hse_id),inspeccion:String(ctx.inspeccion.id)}).toString()}} onClick={event=>{event.preventDefault();if(!ocupado)void permitirCambio().then(acepta=>{if(acepta&&ctx.inspeccion)void navigate({pathname:'/hse/inspecciones',search:'?'+new URLSearchParams({activo:String(ctx.inspeccion.activo_hse_id),inspeccion:String(ctx.inspeccion.id)}).toString()});});}}>Ver en inspecciones</Link>}/>
      <section className="erp-card"><ErpPageHeader level={2} title="Necesidades de reposición" description="Consulta el saldo antes de registrar. Las cantidades repuestas las calcula el backend."/>
        <ErpDataTable rows={ctx.inspeccion.detalles.filter(item=>item.requiere_reposicion)} rowKey={item=>item.id} caption="Necesidades registradas por la inspección" columns={[
          {key:'control',label:'Control',render:item=>`${item.codigo} · ${item.descripcion}`},{key:'producto',label:'Producto',render:item=>`${item.producto_codigo||'—'} · ${item.producto_descripcion||'—'}`},
          {key:'cantidad',label:'Cantidad requerida por inspección',render:item=>`${cantidadInspeccionHse(item.cantidad_reponer)} ${unidadInspeccionHse(item.unidad)}`},
          {key:'accion',label:'Acciones',render:item=><button type="button" className="erp-button" disabled={ocupado} onClick={()=>void seleccionar(item.id)}>Consultar saldo</button>},
        ]}/>
      </section>
    </>}
    {saldoVisible&&saldo&&<form className="hse-editor reposicion-editor" onChange={()=>setSucio(true)} onSubmit={event=>{event.preventDefault();void guardar();}}><fieldset disabled={ocupado}><legend>Reposición de {saldo.producto_codigo}</legend><ErpFormSection title={saldo.producto_descripcion} description={`${saldo.activo_codigo} · Inspección #${saldo.inspeccion_id}`}>
      <p role="status"><ErpStatusBadge tone={saldo.completa?'success':'warning'}>{saldo.completa?'Reposición completa':'Pendiente'}</ErpStatusBadge> · Requerido: {cantidadInspeccionHse(saldo.cantidad_requerida_reponer)} · Repuesto: {cantidadInspeccionHse(saldo.cantidad_repuesta_acumulada)} · Pendiente: {cantidadInspeccionHse(saldo.cantidad_pendiente)} {unidadInspeccionHse(saldo.unidad)}</p>
      <div className="hse-grid">
        <ErpField label="Fecha de reposición" required><input type="date" value={fecha} disabled={saldo.completa} onChange={event=>setFecha(event.target.value)}/></ErpField>
        <ErpField label="Cantidad a reponer" hint={`Opcional. Vacío repone todo el saldo: ${cantidadInspeccionHse(saldo.cantidad_pendiente)} ${unidadInspeccionHse(saldo.unidad)}.`}><input type="number" min="0.0001" step="0.0001" max={Number(saldo.cantidad_pendiente)} value={cantidad} disabled={saldo.completa} onChange={event=>setCantidad(event.target.value)}/></ErpField>
        <ErpField label="Observación de reposición"><textarea value={observacion} disabled={saldo.completa} onChange={event=>setObservacion(event.target.value)}/></ErpField>
      </div>
    </ErpFormSection><ErpFormActions><button type="submit" className="erp-button erp-button-primary" disabled={ocupado||saldo.completa}>{ocupado?'Procesando…':'Revisar reposición'}</button><button type="button" className="erp-button" disabled={ocupado} onClick={()=>void permitirCambio()}>Cerrar reposición</button></ErpFormActions></fieldset></form>}
    {resultado&&resultadoInspeccion===ctx.inspeccion?.id&&('reposicion_id' in resultado?<section className="erp-card hse-replenishment-result"><ErpPageHeader level={2} title="Reposición registrada" description={`${resultado.numero_documento} · ${resultado.producto_codigo} · ${resultado.almacen_codigo}`}/>
      <p role="status">Stock: {cantidadInspeccionHse(resultado.stock_anterior)} → {cantidadInspeccionHse(resultado.stock_nuevo)} {resultado.unidad}. Repuesto: {cantidadInspeccionHse(resultado.cantidad_repuesta)}. Saldo pendiente: {cantidadInspeccionHse(resultado.cantidad_pendiente)}. Costo real: {costoInspeccionHse(resultado.costo_total)}.</p>
      <ErpDataTable rows={resultado.fifo} rowKey={item=>item.lote_id} caption="FIFO aplicado por el backend a la reposición" columns={[
        {key:'lote',label:'Lote',render:item=>item.lote_id},{key:'entrada',label:'Entrada',render:item=>item.fecha_entrada},{key:'cantidad',label:'Cantidad consumida',render:item=>cantidadInspeccionHse(item.cantidad_consumida)},
        {key:'costo',label:'Costo unitario',render:item=>costoInspeccionHse(item.costo_unitario)},{key:'total',label:'Costo total',render:item=>costoInspeccionHse(item.costo_total)},
      ]}/>
    </section>:<p role="status" className="hse-pending-message">{resultado.mensaje} · Inventario {resultado.inventario_codigo} · Operación #{resultado.id}. La reposición permanece pendiente; no se presenta como salida aplicada.</p>)}
  </div>;
}
