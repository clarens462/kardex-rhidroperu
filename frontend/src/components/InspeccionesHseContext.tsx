import { useRef } from 'react';
import type { ReactNode } from 'react';
import type { useInspeccionesHse } from '../hooks/useInspeccionesHse';
import type { InspeccionHse } from '../api/inspeccionesHse';
import { tiposActivosHse } from '../api/activosHse';
import { controlesChecklistHse } from '../api/checklistsHse';
import { cantidadInspeccionHse, resultadosInspeccionHse, unidadInspeccionHse } from '../utils/inspeccionesHse';
import { ErpDataTable } from './erp/ErpDataTable';
import { ErpField } from './erp/ErpForm';
import { ErpPageHeader, ErpState, ErpStatusBadge } from './erp/ErpFeedback';

type Contexto=ReturnType<typeof useInspeccionesHse>;
export function SelectorInspeccionesHse({contexto:ctx,busy=false,beforeChange}: {contexto:Contexto;busy?:boolean;beforeChange?:()=>Promise<boolean>}){
  const lock=useRef(false);
  async function cambiar(accion:()=>void){
    if(lock.current||busy)return;
    lock.current=true;
    try{if(!beforeChange||await beforeChange())accion();}finally{lock.current=false;}
  }
  return <section className="erp-card hse-inspection-selector">
    <ErpPageHeader level={2} title="Activo e inspecciones" description="Consulta las inspecciones disponibles dentro de tu empresa y proyectos autorizados." actions={<button type="button" className="erp-button" disabled={busy||ctx.cargandoActivos} onClick={()=>void cambiar(ctx.actualizar)}>Actualizar inspecciones</button>}/>
    {ctx.errorActivos&&<ErpState kind="error" title="Activos no disponibles" description={ctx.errorActivos} onRetry={ctx.actualizar}/>}
    {ctx.cargandoActivos?<ErpState kind="loading" title="Cargando activos HSE…"/>:<ErpField label="Activo HSE"><select value={ctx.activoId??''} disabled={busy} onChange={event=>{const id=event.target.value ? Number(event.target.value) : null;void cambiar(()=>ctx.cambiarActivo(id));}}><option value="">Seleccionar activo</option>{ctx.activos.map(item=><option key={item.id} value={item.id}>{item.codigo} · {item.nombre} · {tiposActivosHse[item.tipo]??item.tipo}{item.activo?'':' (inactivo)'}</option>)}</select></ErpField>}
    {ctx.activo&&<p>{ctx.activo.asignacion_actual?.proyecto||'Sin proyecto actual'} · {ctx.activo.asignacion_actual?.ubicacion||'Sin ubicación actual'} · Alta {ctx.activo.fecha_alta||'sin fecha'}{ctx.activo.fecha_baja?` · Baja ${ctx.activo.fecha_baja}`:''}</p>}
    {ctx.errorHistorial&&<ErpState kind="error" title="Historial de inspecciones no disponible" description={ctx.errorHistorial} onRetry={ctx.actualizar}/>}
    {ctx.cargandoHistorial?<ErpState kind="loading" title="Cargando inspecciones del activo…"/>:ctx.historial&&<ErpDataTable rows={ctx.historial.inspecciones} rowKey={item=>item.id} caption={`Inspecciones del activo · ${ctx.historial.total_inspecciones} registros`} columns={[
      {key:'fecha',label:'Fecha',render:item=>item.fecha}, {key:'checklist',label:'Checklist',render:item=>`${item.checklist_codigo} · v${item.checklist_version}`},
      {key:'estado',label:'Resultado',render:item=><ErpStatusBadge tone={item.estado_resultado==='CONFORME'?'success':item.estado_resultado==='NO_CONFORME'?'danger':'warning'}>{resultadosInspeccionHse[item.estado_resultado]??item.estado_resultado}</ErpStatusBadge>},
      {key:'inspector',label:'Inspector',render:item=>item.inspector||'Sin inspector'}, {key:'reposiciones',label:'Necesidades de reposición',render:item=>item.total_reposiciones},
      {key:'accion',label:'Acciones',render:item=><button type="button" className="erp-button" disabled={busy} onClick={()=>void cambiar(()=>ctx.cambiarInspeccion(item.id))}>Ver inspección</button>},
    ]}/>}
    {!ctx.activoId&&!ctx.cargandoActivos&&<ErpState kind="empty" title="Selecciona un activo" description="Podrás consultar su historial y registrar las operaciones permitidas."/>}
    {ctx.errorDetalle&&<ErpState kind="error" title="Inspección no disponible" description={ctx.errorDetalle} onRetry={ctx.actualizar}/>}
    {ctx.cargandoDetalle&&<ErpState kind="loading" title="Cargando detalle de inspección…"/>}
  </section>;
}

export function DetalleInspeccionHse({inspeccion:item,actions}: {inspeccion:InspeccionHse;actions?:ReactNode}){
  return <section className="erp-card hse-inspection-detail"><ErpPageHeader level={2} title={`Inspección #${item.id} · ${item.activo_codigo}`} description={`${item.fecha} · ${item.checklist_codigo} v${item.checklist_version} · ${item.inspector||'Sin inspector'}`} actions={actions}/>
    <p><ErpStatusBadge tone={item.estado_resultado==='CONFORME'?'success':item.estado_resultado==='NO_CONFORME'?'danger':'warning'}>{resultadosInspeccionHse[item.estado_resultado]??item.estado_resultado}</ErpStatusBadge> · {item.total_conformes} conformes · {item.total_observados} observados · {item.total_no_conformes} no conformes · {item.total_no_evaluados} sin evaluar.</p>
    {item.observacion_general&&<p>{item.observacion_general}</p>}
    <ErpDataTable rows={item.detalles} rowKey={row=>row.id} caption="Resultados de los controles calculados por el servidor" columns={[
      {key:'control',label:'Control',render:row=><>{row.codigo} · {row.descripcion}<small className="hse-muted">{controlesChecklistHse[row.tipo_control]??row.tipo_control} · {row.obligatorio?'Obligatorio':'Opcional'}</small></>},
      {key:'respuesta',label:'Respuesta',render:row=>row.tipo_control==='CANTIDAD'?`${cantidadInspeccionHse(row.cantidad_actual)} / ${cantidadInspeccionHse(row.cantidad_requerida)} ${unidadInspeccionHse(row.unidad)}`:row.tipo_control==='CUMPLIMIENTO'?row.cumple===null?'Sin evaluar':row.cumple?'Cumple':'No cumple':row.tipo_control==='VENCIMIENTO'?row.fecha_vencimiento||'Sin evaluar':row.tipo_control==='ESTADO'?row.estado_item||'Sin evaluar':row.observacion||'Sin evaluar'},
      {key:'resultado',label:'Resultado',render:row=><ErpStatusBadge tone={row.resultado_item==='CONFORME'?'success':row.resultado_item==='NO_CONFORME'?'danger':'warning'}>{resultadosInspeccionHse[row.resultado_item]??row.resultado_item}</ErpStatusBadge>},
      {key:'reposicion',label:'Reposición requerida',render:row=>row.requiere_reposicion?`${cantidadInspeccionHse(row.cantidad_reponer)} ${unidadInspeccionHse(row.unidad)} · ${row.producto_codigo||''}`:'No requiere'},
      {key:'observacion',label:'Observación',render:row=>row.observacion||'—'},
    ]}/>
  </section>;
}
