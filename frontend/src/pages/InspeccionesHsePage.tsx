import { useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { mensajeApi } from '../api/client';
import { listarChecklistsHse, controlesChecklistHse } from '../api/checklistsHse';
import type { ChecklistHse, ChecklistItemHse } from '../api/checklistsHse';
import type { ActivoHse } from '../api/activosHse';
import { crearInspeccionHse } from '../api/inspeccionesHse';
import type { RespuestaControlHse } from '../api/inspeccionesHse';
import { listarTrabajadoresHse } from '../api/personalHse';
import type { TrabajadorHse } from '../api/personalHse';
import { useInspeccionesHse } from '../hooks/useInspeccionesHse';
import { DetalleInspeccionHse, SelectorInspeccionesHse } from '../components/InspeccionesHseContext';
import { ErpField, ErpFormActions, ErpFormSection } from '../components/erp/ErpForm';
import { ErpPageHeader, ErpState } from '../components/erp/ErpFeedback';
import { useErpConfirmation } from '../components/erp/useErpConfirmation';
import { cantidadInspeccionHse, fechaLocalHse, unidadInspeccionHse } from '../utils/inspeccionesHse';
import './ActivosHsePage.css';
import './InspeccionesHsePage.css';

interface Respuesta {valor:string;observacion:string}
const vigente=(item:ChecklistHse,activo:ActivoHse,fecha:string)=>item.activo&&item.tipo_activo===activo.tipo&&(!item.vigencia_desde||item.vigencia_desde<=fecha)&&(!item.vigencia_hasta||item.vigencia_hasta>=fecha);

export function InspeccionesHsePage(){
  const ctx=useInspeccionesHse();
  const navigate=useNavigate();
  const [editorActivo,setEditorActivo]=useState<ActivoHse|null>(null);
  const [checklists,setChecklists]=useState<ChecklistHse[]>([]);
  const [personal,setPersonal]=useState<TrabajadorHse[]>([]);
  const [fecha,setFecha]=useState(fechaLocalHse);
  const [inspector,setInspector]=useState('');
  const [observacion,setObservacion]=useState('');
  const [respuestas,setRespuestas]=useState<Record<number,Respuesta>>({});
  const [cargando,setCargando]=useState(false);
  const [errorCatalogo,setErrorCatalogo]=useState('');
  const [errorPersonal,setErrorPersonal]=useState('');
  const [error,setError]=useState('');
  const [aviso,setAviso]=useState('');
  const [ocupado,setOcupado]=useState(false);
  const lock=useRef(false);
  const secuencia=useRef(0);
  const errorRef=useRef<HTMLDivElement>(null);
  const {request,dialog}=useErpConfirmation();
  const candidatos=editorActivo&&fecha ? checklists.filter(item=>vigente(item,editorActivo,fecha)) : [];
  const checklist=candidatos.length===1?candidatos[0]:null;
  const controles=checklist?.items.filter(item=>item.activo)??[];
  const editorVisible=editorActivo!==null&&editorActivo.id===ctx.activoId;
  function fallo(texto:string){setError(texto);window.setTimeout(()=>errorRef.current?.focus(),0);}
  function cerrar(){secuencia.current++;setEditorActivo(null);setError('');}
  async function permitirCambio(){
    if(!editorActivo)return true;
    const acepta=await request({title:'Cambiar contexto de inspección',confirmLabel:'Cambiar y descartar edición',body:<p>La inspección de {editorActivo.codigo} aún no se ha registrado. Al cambiar de contexto se descartarán sus respuestas.</p>});
    if(acepta)cerrar();return acepta;
  }
  async function abrir(){
    if(!ctx.activo||lock.current)return;
    const turno=++secuencia.current;
    setEditorActivo(ctx.activo);setFecha(fechaLocalHse());setInspector('');setObservacion('');setRespuestas({});setError('');setAviso('');setErrorCatalogo('');setErrorPersonal('');setCargando(true);setChecklists([]);
    const [plantillas,workers]=await Promise.allSettled([listarChecklistsHse(),listarTrabajadoresHse()]);
    if(turno!==secuencia.current)return;
    if(plantillas.status==='fulfilled')setChecklists(plantillas.value);else setErrorCatalogo(mensajeApi(plantillas.reason));
    if(workers.status==='fulfilled')setPersonal(workers.value);else setErrorPersonal(mensajeApi(workers.reason));
    setCargando(false);
  }
  async function cambiarFecha(valor:string){
    if(lock.current||!editorActivo)return;
    const nuevos=checklists.filter(item=>vigente(item,editorActivo,valor));
    const nuevoId=nuevos.length===1?nuevos[0].id:null;
    if(nuevoId!==checklist?.id&&Object.values(respuestas).some(item=>item.valor||item.observacion)){
      lock.current=true;
      const acepta=await request({title:'Cambiar checklist de la inspección',confirmLabel:'Cambiar fecha y respuestas',body:<p>La fecha seleccionada puede corresponder a otra versión de checklist. Al continuar se quitarán las respuestas del formulario; las inspecciones registradas permanecen intactas.</p>});
      lock.current=false;if(!acepta)return;setRespuestas({});
    }
    setFecha(valor);
  }
  function responder(id:number,cambios:Partial<Respuesta>){setRespuestas(actual=>({...actual,[id]:{...(actual[id]??{valor:'',observacion:''}),...cambios}}));}
  function datosRespuesta(item:ChecklistItemHse):RespuestaControlHse{
    const respuesta=respuestas[item.id];
    const base={checklist_item_id:item.id,observacion:respuesta.observacion.trim()||null};
    if(item.tipo_control==='CUMPLIMIENTO')return {...base,cumple:respuesta.valor==='SI'};
    if(item.tipo_control==='CANTIDAD')return {...base,cantidad_actual:Number(respuesta.valor)};
    if(item.tipo_control==='ESTADO')return {...base,estado_item:respuesta.valor};
    if(item.tipo_control==='VENCIMIENTO')return {...base,fecha_vencimiento:respuesta.valor};
    return {...base,observacion:respuesta.valor.trim()};
  }
  async function guardar(){
    if(lock.current||!editorActivo||!editorVisible||!checklist||cargando)return;
    setError('');
    const invalido=controles.find(item=>{
      const respuesta=respuestas[item.id];const valor=respuesta?.valor.trim()??'';
      return (item.obligatorio&&!valor)||(!valor&&Boolean(respuesta?.observacion.trim()))||(valor&&item.tipo_control==='CANTIDAD'&&(!Number.isFinite(Number(valor))||Number(valor)<0));
    });
    if(invalido){fallo(`Revisa el control ${invalido.codigo}. Responde los controles obligatorios y completa la respuesta si agregas una observación.`);return;}
    const respondidos=controles.filter(item=>respuestas[item.id]?.valor.trim());
    if(!respondidos.length){fallo('Responde al menos un control para registrar la inspección.');return;}
    lock.current=true;
    const acepta=await request({title:'Registrar inspección HSE',confirmLabel:'Registrar inspección',body:<><p>{editorActivo.codigo} · {editorActivo.nombre} · {fecha}.</p><p>Checklist: {checklist.codigo} v{checklist.version}. Inspector: {personal.find(item=>item.id===Number(inspector))?.nombre_completo||'Sin inspector especificado'}.</p><ul>{respondidos.map(item=><li key={item.id}>{item.codigo} · {item.descripcion}: {respuestas[item.id].valor}{item.tipo_control==='CANTIDAD'?` ${unidadInspeccionHse(item.unidad)}`:''}</li>)}</ul><p>El servidor verificará la versión y la asignación vigente en la fecha indicada, calculará los resultados y las necesidades de reposición. Registrar la inspección no ejecuta una reposición.</p></>});
    if(!acepta){lock.current=false;return;}
    setOcupado(true);
    try{
      const resultado=await crearInspeccionHse({activo_hse_id:editorActivo.id,fecha,inspector_trabajador_id:inspector ? Number(inspector) : null,observacion_general:observacion.trim()||null,detalles:respondidos.map(datosRespuesta)});
      cerrar();setAviso('Inspección registrada. Los resultados mostrados corresponden al servidor.');ctx.cambiarInspeccion(resultado.id,resultado.activo_hse_id);ctx.actualizar();
    }catch(e){fallo(mensajeApi(e));}finally{lock.current=false;setOcupado(false);}
  }
  return <div className="erp-page inspecciones-hse-page">{dialog}<ErpPageHeader title="Inspecciones HSE" module="HSE" description="Evaluación de activos con la versión vigente del checklist y resultados trazables." actions={<button type="button" className="erp-button erp-button-primary" disabled={ocupado||ctx.cargandoActivos||!ctx.activo||editorActivo!==null} onClick={()=>void abrir()}>Nueva inspección</button>}/>
    {error&&<div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="No se pudo registrar la inspección" description={error}/></div>}{aviso&&<p className="hse-status" role="status">{aviso}</p>}
    <SelectorInspeccionesHse contexto={ctx} busy={ocupado} beforeChange={permitirCambio}/>
    {editorActivo&&!editorVisible&&<ErpState kind="error" title="Cambió el activo del formulario" description="Cierra la edición y vuelve a abrirla en el activo deseado." onRetry={cerrar}/>}
    {editorVisible&&editorActivo&&<form className="hse-editor inspeccion-editor" onSubmit={event=>{event.preventDefault();void guardar();}}><fieldset disabled={ocupado}><legend>Inspección de {editorActivo.codigo}</legend>
      <ErpFormSection title="Datos de inspección"><div className="hse-grid">
        <ErpField label="Fecha de inspección" required hint={`Alta: ${editorActivo.fecha_alta||'Sin fecha'}${editorActivo.fecha_baja?` · Baja: ${editorActivo.fecha_baja}`:''}`}><input type="date" min={editorActivo.fecha_alta||undefined} max={editorActivo.fecha_baja||undefined} value={fecha} onChange={event=>void cambiarFecha(event.target.value)}/></ErpField>
        <ErpField label="Inspector"><select disabled={Boolean(errorPersonal)||cargando} value={inspector} onChange={event=>setInspector(event.target.value)}><option value="">Sin inspector especificado</option>{personal.filter(item=>item.activo).map(item=><option key={item.id} value={item.id}>{item.nombre_completo}</option>)}</select></ErpField>
        <ErpField label="Observación general"><textarea value={observacion} onChange={event=>setObservacion(event.target.value)}/></ErpField>
      </div>{errorPersonal&&<ErpState kind="error" title="Catálogo de inspectores no disponible" description={errorPersonal}/>}</ErpFormSection>
      {cargando?<ErpState kind="loading" title="Cargando checklist y personal…"/>:errorCatalogo?<ErpState kind="error" title="No se pudo cargar el checklist" description={errorCatalogo} onRetry={()=>void abrir()}/>:!checklist?<ErpState kind="error" title={candidatos.length>1?'Hay más de un checklist vigente':'No hay checklist vigente para esta fecha'} description="Revisa las versiones y vigencias en Activos y checklists antes de registrar la inspección."/>:<>
        <ErpPageHeader level={2} title={`${checklist.codigo} · Versión ${checklist.version}`} description={checklist.nombre}/>
        {!controles.length&&<ErpState kind="empty" title="La versión no tiene controles activos"/>}
        {controles.map(item=><ErpFormSection key={item.id} title={`${item.codigo} · ${item.descripcion}`} description={`${controlesChecklistHse[item.tipo_control]||item.tipo_control} · ${item.obligatorio?'Obligatorio':'Opcional: puedes dejarlo sin evaluar'}${item.cantidad_requerida===null?'':` · Requerido: ${cantidadInspeccionHse(item.cantidad_requerida)} ${unidadInspeccionHse(item.unidad)}`}`}><div className="hse-grid">
          {item.tipo_control==='CUMPLIMIENTO'?<ErpField label={`Cumplimiento de ${item.codigo}`} required={item.obligatorio}><select value={respuestas[item.id]?.valor??''} onChange={event=>responder(item.id,{valor:event.target.value})}><option value="">Sin responder</option><option value="SI">Cumple</option><option value="NO">No cumple</option></select></ErpField>:item.tipo_control==='CANTIDAD'?<ErpField label={`Cantidad observada de ${item.codigo}`} required={item.obligatorio}><input type="number" min="0" step="0.0001" value={respuestas[item.id]?.valor??''} onChange={event=>responder(item.id,{valor:event.target.value})}/></ErpField>:item.tipo_control==='ESTADO'?<ErpField label={`Estado de ${item.codigo}`} required={item.obligatorio}><select value={respuestas[item.id]?.valor??''} onChange={event=>responder(item.id,{valor:event.target.value})}><option value="">Sin responder</option><option value="BUENO">Bueno</option><option value="REGULAR">Regular</option><option value="MALO">Malo</option></select></ErpField>:item.tipo_control==='VENCIMIENTO'?<ErpField label={`Vencimiento de ${item.codigo}`} required={item.obligatorio}><input type="date" value={respuestas[item.id]?.valor??''} onChange={event=>responder(item.id,{valor:event.target.value})}/></ErpField>:<ErpField label={`Respuesta de ${item.codigo}`} required={item.obligatorio}><textarea value={respuestas[item.id]?.valor??''} onChange={event=>responder(item.id,{valor:event.target.value})}/></ErpField>}
          {item.tipo_control!=='TEXTO'&&<ErpField label={`Observación de ${item.codigo}`}><textarea value={respuestas[item.id]?.observacion??''} onChange={event=>responder(item.id,{observacion:event.target.value})}/></ErpField>}
        </div></ErpFormSection>)}
      </>}
      <ErpFormActions><button type="submit" className="erp-button erp-button-primary" disabled={ocupado||cargando||!checklist||!controles.length}>{ocupado?'Registrando…':'Revisar inspección'}</button><button type="button" className="erp-button" disabled={ocupado} onClick={cerrar}>Cancelar inspección</button><Link className="erp-button" aria-disabled={ocupado} to={{pathname:'/hse/activos',search:'?'+new URLSearchParams({tab:'checklists'}).toString()}} onClick={event=>{event.preventDefault();if(!ocupado)void permitirCambio().then(acepta=>{if(acepta)void navigate({pathname:'/hse/activos',search:'?'+new URLSearchParams({tab:'checklists'}).toString()});});}}>Gestionar checklists</Link></ErpFormActions>
    </fieldset></form>}
    {ctx.inspeccion&&<DetalleInspeccionHse inspeccion={ctx.inspeccion} actions={<Link className="erp-button" aria-disabled={ocupado} to={{pathname:'/hse/reposiciones',search:'?'+new URLSearchParams({activo:String(ctx.inspeccion.activo_hse_id),inspeccion:String(ctx.inspeccion.id)}).toString()}} onClick={event=>{event.preventDefault();if(!ocupado)void permitirCambio().then(acepta=>{if(acepta&&ctx.inspeccion)void navigate({pathname:'/hse/reposiciones',search:'?'+new URLSearchParams({activo:String(ctx.inspeccion.activo_hse_id),inspeccion:String(ctx.inspeccion.id)}).toString()});});}}>Consultar reposiciones</Link>}/>}
  </div>;
}
