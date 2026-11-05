import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
import { mensajeApi } from '../api/client';
import { agregarSeguimientoMaar, anularMaar, cerrarMaar, crearMaar, estadosMaar, listarMaars, obtenerMaar, riesgosMaar, seguimientosMaar, tiposHallazgoMaar, tiposSeguimientoMaar } from '../api/maar';
import type { FiltrosMaar, Maar, MaarDatos, SeguimientoMaar } from '../api/maar';
import { listarProyectos } from '../api/proyectos';
import type { Proyecto } from '../types/proyecto';
import { listarTrabajadoresHse } from '../api/personalHse';
import type { TrabajadorHse } from '../api/personalHse';
import { EvidenciasMaarPanel } from '../components/EvidenciasMaarPanel';
import { ErpDataTable } from '../components/erp/ErpDataTable';
import { ErpField, ErpFormActions, ErpFormSection } from '../components/erp/ErpForm';
import { ErpPageHeader, ErpState, ErpStatusBadge } from '../components/erp/ErpFeedback';
import { useErpConfirmation } from '../components/erp/useErpConfirmation';
import { fechaLocalHse } from '../utils/inspeccionesHse';
import './ActivosHsePage.css';
import './MaarPage.css';

const nuevo=():MaarDatos=>({fecha:fechaLocalHse(),proyecto_id:0,trabajador_observado_id:null,supervisor_id:null,tipo_hallazgo:'CONDICION_INSEGURA',nivel_riesgo:'MEDIO',descripcion_hallazgo:'',ubicacion:null,accion_inmediata:null,accion_correctiva:null,responsable_accion_id:null,fecha_compromiso:null});
const positivo=(value:string|null)=>value&&/^\d+$/.test(value)&&Number.isSafeInteger(Number(value))&&Number(value)>0 ? Number(value) : null;
const terminal=(item:Maar)=>item.estado==='CERRADO'||item.estado==='ANULADO';
interface Detalle {id:number;key:string;maar:Maar|null;historial:SeguimientoMaar[];error:string;errorHistorial:string}

export function MaarPage(){
  const [params,setParams]=useSearchParams();
  const [listado,setListado]=useState<{key:string;items:Maar[];error:string}>({key:'',items:[],error:''});
  const [version,setVersion]=useState(0);
  const [detalleVersion,setDetalleVersion]=useState(0);
  const [detalle,setDetalle]=useState<Detalle|null>(null);
  const [proyectos,setProyectos]=useState<Proyecto[]>([]);
  const [personal,setPersonal]=useState<TrabajadorHse[]>([]);
  const [cargandoCatalogos,setCargandoCatalogos]=useState(true);
  const [catalogoVersion,setCatalogoVersion]=useState(0);
  const [errorProyectos,setErrorProyectos]=useState('');
  const [errorPersonal,setErrorPersonal]=useState('');
  const [error,setError]=useState('');
  const [aviso,setAviso]=useState('');
  const [ocupado,setOcupado]=useState(false);
  const [modo,setModo]=useState<'crear'|'seguimiento'|'cerrar'|'anular'|null>(null);
  const [objetivo,setObjetivo]=useState<Maar|null>(null);
  const [datos,setDatos]=useState<MaarDatos>(nuevo);
  const [fechaAccion,setFechaAccion]=useState(fechaLocalHse);
  const [tipoSeguimiento,setTipoSeguimiento]=useState('SEGUIMIENTO');
  const [comentario,setComentario]=useState('');
  const [avance,setAvance]=useState('');
  const [responsable,setResponsable]=useState<number|null>(null);
  const [erroresCampo,setErroresCampo]=useState<Record<string,string>>({});
  const lock=useRef(false);
  const detalleSecuencia=useRef(0);
  const errorRef=useRef<HTMLDivElement>(null);
  const {request,dialog}=useErpConfirmation();
  const seleccionado=positivo(params.get('reporte'));
  const filtrosKey=JSON.stringify({proyecto_id:positivo(params.get('proyecto'))??undefined,estado:params.get('estado')||undefined,tipo_hallazgo:params.get('hallazgo')||undefined,nivel_riesgo:params.get('riesgo')||undefined,trabajador_observado_id:positivo(params.get('trabajador'))??undefined,fecha_desde:params.get('desde')||undefined,fecha_hasta:params.get('hasta')||undefined});
  const listadoKey=`${filtrosKey}:${version}`;
  const detalleKey=`${seleccionado}:${detalleVersion}`;
  const actual=detalle?.id===seleccionado ? detalle.maar : null;
  const history=detalle?.id===seleccionado ? detalle.historial : [];
  useEffect(()=>{
    let vigente=true;
    const filtros:FiltrosMaar=JSON.parse(filtrosKey);
    void listarMaars(filtros).then(items=>{if(vigente)setListado({key:listadoKey,items,error:''});}).catch(e=>{if(vigente)setListado({key:listadoKey,items:[],error:mensajeApi(e)});});
    return()=>{vigente=false;};
  },[filtrosKey,listadoKey]);
  useEffect(()=>{
    let vigente=true;
    Promise.allSettled([listarProyectos({soloActivos:false}),listarTrabajadoresHse()]).then(([obras,workers])=>{
      if(!vigente)return;
      if(obras.status==='fulfilled')setProyectos(obras.value);else setErrorProyectos(mensajeApi(obras.reason));
      if(workers.status==='fulfilled')setPersonal(workers.value);else setErrorPersonal(mensajeApi(workers.reason));
      setCargandoCatalogos(false);
    });return()=>{vigente=false;};
  },[catalogoVersion]);
  useEffect(()=>{
    if(seleccionado===null)return;
    let vigente=true;const turno=++detalleSecuencia.current;
    Promise.allSettled([obtenerMaar(seleccionado),seguimientosMaar(seleccionado)]).then(([core,hist])=>{
      if(!vigente||turno!==detalleSecuencia.current)return;
      setDetalle({id:seleccionado,key:detalleKey,maar:core.status==='fulfilled'?core.value:null,historial:hist.status==='fulfilled'?hist.value.seguimientos:[],error:core.status==='rejected'?mensajeApi(core.reason):'',errorHistorial:hist.status==='rejected'?mensajeApi(hist.reason):''});
    });return()=>{vigente=false;};
  },[seleccionado,detalleKey]);
  useEffect(()=>{if(error)errorRef.current?.focus();},[error]);
  function actualizar(){setVersion(value=>value+1);setDetalleVersion(value=>value+1);}
  function aplicar(item:Maar,historial?:SeguimientoMaar[]){setDetalle(prev=>({id:item.id,key:`${item.id}:${detalleVersion}`,maar:item,historial:historial??(prev?.id===item.id ? prev.historial : []),error:'',errorHistorial:''}));}
  function cancelar(){setModo(null);setObjetivo(null);setError('');setErroresCampo({});}
  async function permitirCambio(){
    if(!modo)return true;
    const acepta=await request({title:'Cambiar reporte MAAR',confirmLabel:'Cambiar y descartar edición',body:<p>Hay un formulario sin registrar. Al continuar se descartarán sus datos; los reportes guardados se conservan.</p>});
    if(acepta)cancelar();return acepta;
  }
  async function ver(id:number|null){
    if(lock.current||ocupado||!await permitirCambio())return;
    setAviso('');setError('');setParams(current=>{const next=new URLSearchParams(current);if(id===null)next.delete('reporte');else next.set('reporte',String(id));return next;});
  }
  function abrir(next:'crear'|'seguimiento'|'cerrar'|'anular'){
    setModo(next);setObjetivo(next==='crear'?null:actual);setError('');setAviso('');setErroresCampo({});
    if(next==='crear')setDatos(nuevo());
    setFechaAccion(fechaLocalHse());setTipoSeguimiento('SEGUIMIENTO');setComentario('');setAvance('');setResponsable(null);
  }
  function filtrar(event:FormEvent<HTMLFormElement>){
    event.preventDefault();const form=new FormData(event.currentTarget);const desde=String(form.get('desde')||'');const hasta=String(form.get('hasta')||'');
    if(desde&&hasta&&desde>hasta){setError('La fecha inicial del filtro no puede ser posterior a la final.');return;}
    setError('');setParams(current=>{const next=new URLSearchParams(current);for(const key of ['proyecto','estado','hallazgo','riesgo','trabajador','desde','hasta']){const value=String(form.get(key)||'');if(value)next.set(key,value);else next.delete(key);}return next;});
  }
  async function guardar(){
    if(lock.current||ocupado||!modo)return;
    setError('');setErroresCampo({});
    if(modo==='crear'){
      if(!datos.proyecto_id||!datos.fecha||datos.descripcion_hallazgo.trim().length<2){setError('Completa proyecto, fecha y descripción del hallazgo.');return;}
      if(['ACTO_INSEGURO','ACTO_Y_CONDICION'].includes(datos.tipo_hallazgo)&&!datos.trabajador_observado_id){setErroresCampo({trabajador:'Este tipo de hallazgo requiere trabajador observado.'});setError('Selecciona el trabajador observado.');return;}
      if(datos.fecha_compromiso&&datos.fecha_compromiso<datos.fecha){setErroresCampo({compromiso:'La fecha de compromiso no puede ser anterior al hallazgo.'});setError('Revisa la fecha de compromiso.');return;}
    }else{
      if(!objetivo||objetivo.id!==seleccionado){setError('El reporte seleccionado cambió. Cancela la edición y vuelve a abrir el formulario.');return;}
      if(actual&&terminal(actual)){setError('El reporte ya está cerrado o anulado. Actualiza su detalle.');return;}
      if(comentario.trim().length<2){setError(modo==='anular'?'Indica el motivo de anulación.':modo==='cerrar'?'Describe el resultado del cierre.':'Escribe el comentario del seguimiento.');return;}
      if(modo!=='anular'&&(!fechaAccion||fechaAccion<objetivo.fecha)){setError('La fecha de la operación no puede ser anterior a la fecha del MAAR.');return;}
      if(modo==='seguimiento'&&avance&&(!Number.isInteger(Number(avance))||Number(avance)<0||Number(avance)>100)){setError('El avance debe ser un entero entre 0 y 100, o dejarse vacío.');return;}
    }
    lock.current=true;
    const acepta=await request({title:modo==='crear'?'Registrar MAAR':modo==='seguimiento'?'Registrar seguimiento MAAR':modo==='cerrar'?'Cerrar MAAR':'Anular MAAR',confirmLabel:modo==='crear'?'Registrar hallazgo':modo==='seguimiento'?'Agregar seguimiento':modo==='cerrar'?'Confirmar cierre':'Confirmar anulación',destructive:modo==='anular',body:modo==='crear'?<><p>{datos.fecha} · {proyectos.find(item=>item.id===datos.proyecto_id)?.nombre}.</p><p>{tiposHallazgoMaar[datos.tipo_hallazgo]} · Riesgo {riesgosMaar[datos.nivel_riesgo]}.</p><p>{datos.descripcion_hallazgo}</p><p>El servidor asignará el código y registrará el estado inicial.</p></>:<><p>{objetivo?.codigo} · {objetivo?.proyecto}.</p>{modo!=='anular'&&<p>Fecha: {fechaAccion}.</p>}<p>{comentario}</p>{modo==='seguimiento'&&<p>Tipo: {tiposSeguimientoMaar[tipoSeguimiento]} · Avance: {avance||'No informado'}{avance?'%':''}.</p>}{modo==='cerrar'&&<p>El backend registrará el cierre y su seguimiento de cierre. Después podrás adjuntar evidencia de cierre asociada a ese seguimiento.</p>}{modo==='anular'&&<p>Se conservará el reporte como anulado. No admitirá nuevos seguimientos ni evidencias.</p>}</>});
    if(!acepta){lock.current=false;return;}
    setOcupado(true);detalleSecuencia.current++;
    try{
      if(modo==='crear'){
        const result=await crearMaar({...datos,descripcion_hallazgo:datos.descripcion_hallazgo.trim()});aplicar(result);setParams(current=>{const next=new URLSearchParams(current);next.set('reporte',String(result.id));return next;});
      }else if(modo==='seguimiento'&&objetivo)await agregarSeguimientoMaar(objetivo.id,{fecha:fechaAccion,tipo:tipoSeguimiento,comentario:comentario.trim(),porcentaje_avance:avance ? Number(avance) : null,responsable_id:responsable});
      else if(modo==='cerrar'&&objetivo){const result=await cerrarMaar(objetivo.id,{fecha_cierre:fechaAccion,resultado_cierre:comentario.trim()});aplicar(result.maar,result.seguimientos);}
      else if(objetivo)aplicar(await anularMaar(objetivo.id,comentario.trim()));
      cancelar();setAviso('Operación registrada correctamente.');actualizar();
    }catch(e){setError(mensajeApi(e,'No se confirmó la operación. Revisa el estado del reporte antes de reintentar.'));actualizar();}
    finally{lock.current=false;setOcupado(false);}
  }
  const personas=(label:string,value:number|null,onChange:(id:number|null)=>void,required=false,errorCampo?:string)=><ErpField label={label} required={required} error={errorCampo}><select disabled={cargandoCatalogos||Boolean(errorPersonal)} value={value??''} onChange={event=>onChange(event.target.value ? Number(event.target.value) : null)}><option value="">Sin especificar</option>{personal.filter(item=>item.activo).map(item=><option key={item.id} value={item.id}>{item.nombre_completo} · {item.documento||'Sin documento'}</option>)}</select></ErpField>;
  return <div className="erp-page maar-page">{dialog}<ErpPageHeader title="MAAR" module="HSE" description="Hallazgos, acciones, seguimientos y evidencias privadas por proyecto." actions={<><button type="button" className="erp-button" disabled={ocupado} onClick={actualizar}>Actualizar reportes</button><button type="button" className="erp-button erp-button-primary" disabled={ocupado||modo!==null||cargandoCatalogos} onClick={()=>abrir('crear')}>Nuevo MAAR</button></>}/>
    {error&&<div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="Revisa el reporte" description={error}/>{erroresCampo.compromiso&&<a href="#maar-compromiso">Revisar fecha de compromiso</a>}</div>}{aviso&&<p role="status" className="hse-status">{aviso}</p>}
    <section className="erp-card"><form key={filtrosKey} className="maar-filtros" onSubmit={filtrar}><fieldset disabled={ocupado}><legend>Filtrar reportes</legend><div className="hse-grid">
      <ErpField label="Proyecto del filtro"><select name="proyecto" defaultValue={params.get('proyecto')||''}><option value="">Todos los proyectos autorizados</option>{proyectos.map(item=><option key={item.id} value={item.id}>{item.nombre}{item.estado==='ACTIVO'?'':' (inactivo)'}</option>)}</select></ErpField>
      <ErpField label="Estado del filtro"><select name="estado" defaultValue={params.get('estado')||''}><option value="">Todos</option>{Object.entries(estadosMaar).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></ErpField>
      <ErpField label="Tipo de hallazgo del filtro"><select name="hallazgo" defaultValue={params.get('hallazgo')||''}><option value="">Todos</option>{Object.entries(tiposHallazgoMaar).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></ErpField>
      <ErpField label="Riesgo del filtro"><select name="riesgo" defaultValue={params.get('riesgo')||''}><option value="">Todos</option>{Object.entries(riesgosMaar).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></ErpField>
      <ErpField label="Trabajador del filtro"><select name="trabajador" defaultValue={params.get('trabajador')||''}><option value="">Todos</option>{personal.map(item=><option key={item.id} value={item.id}>{item.nombre_completo}{item.activo?'':' (inactivo)'}</option>)}</select></ErpField>
      <ErpField label="Desde"><input name="desde" type="date" defaultValue={params.get('desde')||''}/></ErpField><ErpField label="Hasta"><input name="hasta" type="date" defaultValue={params.get('hasta')||''}/></ErpField>
    </div><ErpFormActions><button type="submit" className="erp-button" disabled={ocupado}>Aplicar filtros</button><button type="button" className="erp-button" disabled={ocupado} onClick={()=>setParams(current=>{const next=new URLSearchParams();const id=current.get('reporte');if(id)next.set('reporte',id);return next;})}>Limpiar filtros</button></ErpFormActions></fieldset></form>
      {listado.key!==listadoKey?<ErpState kind="loading" title="Cargando reportes MAAR…"/>:listado.error?<ErpState kind="error" title="Reportes no disponibles" description={listado.error} onRetry={actualizar}/>:<ErpDataTable rows={listado.items} rowKey={item=>item.id} caption="Reportes MAAR autorizados" searchText={item=>`${item.codigo} ${item.proyecto||''} ${item.descripcion_hallazgo} ${item.trabajador_observado||''}`} columns={[
        {key:'codigo',label:'Código / fecha',render:item=><>{item.codigo}<small className="hse-muted">{item.fecha}</small></>,value:item=>item.codigo}, {key:'proyecto',label:'Proyecto',render:item=>item.proyecto||'—'}, {key:'hallazgo',label:'Hallazgo',render:item=>tiposHallazgoMaar[item.tipo_hallazgo]||item.tipo_hallazgo},
        {key:'riesgo',label:'Riesgo',render:item=><ErpStatusBadge tone={['ALTO','CRITICO'].includes(item.nivel_riesgo)?'danger':item.nivel_riesgo==='MEDIO'?'warning':'neutral'}>{riesgosMaar[item.nivel_riesgo]||item.nivel_riesgo}</ErpStatusBadge>},
        {key:'estado',label:'Estado',render:item=><ErpStatusBadge tone={item.estado==='CERRADO'?'success':item.estado==='ANULADO'?'danger':item.estado==='EN_SEGUIMIENTO'?'warning':'neutral'}>{estadosMaar[item.estado]||item.estado}</ErpStatusBadge>},
        {key:'evidencias',label:'Evidencias / seguimientos',render:item=>`${item.total_evidencias} / ${item.total_seguimientos}`},{key:'accion',label:'Acciones',render:item=><button type="button" className="erp-button" disabled={ocupado} onClick={()=>void ver(item.id)}>Ver MAAR</button>},
      ]}/>}
    </section>
    {seleccionado!==null&&(!detalle||detalle.id!==seleccionado)&&<ErpState kind="loading" title="Cargando MAAR y seguimientos…"/>}
    {detalle?.id===seleccionado&&detalle.error&&<ErpState kind="error" title="MAAR no disponible" description={detalle.error} onRetry={()=>setDetalleVersion(value=>value+1)}/>}
    {actual&&<section className="erp-card maar-detalle" aria-busy={detalle?.key!==detalleKey}><ErpPageHeader level={2} title={actual.codigo} description={`${actual.fecha} · ${actual.proyecto||'Proyecto autorizado'}`} actions={<><button type="button" className="erp-button" disabled={ocupado||modo!==null||terminal(actual)} onClick={()=>abrir('seguimiento')}>Agregar seguimiento</button><button type="button" className="erp-button" disabled={ocupado||modo!==null||terminal(actual)} onClick={()=>abrir('cerrar')}>Cerrar MAAR</button><button type="button" className="erp-button erp-button-danger" disabled={ocupado||modo!==null||terminal(actual)} onClick={()=>abrir('anular')}>Anular MAAR</button><button type="button" className="erp-button" disabled={ocupado} onClick={()=>void ver(null)}>Cerrar detalle</button></>}/>
      <p><ErpStatusBadge tone={actual.estado==='CERRADO'?'success':actual.estado==='ANULADO'?'danger':'warning'}>{estadosMaar[actual.estado]}</ErpStatusBadge> · {tiposHallazgoMaar[actual.tipo_hallazgo]} · Riesgo {riesgosMaar[actual.nivel_riesgo]}</p><p className="maar-texto">{actual.descripcion_hallazgo}</p>
      <dl className="hse-ficha"><div><dt>Trabajador observado / cargo</dt><dd>{actual.trabajador_observado||'Sin especificar'} / {actual.cargo_snapshot||'—'}</dd></div><div><dt>Supervisor</dt><dd>{actual.supervisor||'Sin especificar'}</dd></div><div><dt>Responsable / compromiso</dt><dd>{actual.responsable_accion||'Sin especificar'} / {actual.fecha_compromiso||'Sin fecha'}</dd></div><div><dt>Ubicación</dt><dd>{actual.ubicacion||'—'}</dd></div><div><dt>Acción inmediata</dt><dd>{actual.accion_inmediata||'—'}</dd></div><div><dt>Acción correctiva</dt><dd>{actual.accion_correctiva||'—'}</dd></div></dl>
      {actual.resultado_cierre&&<p>Resultado del cierre ({actual.fecha_cierre}): {actual.resultado_cierre}</p>}{actual.motivo_anulacion&&<p>Motivo de anulación: {actual.motivo_anulacion}</p>}
      {detalle?.errorHistorial?<ErpState kind="error" title="Seguimientos no disponibles" description={detalle.errorHistorial} onRetry={()=>setDetalleVersion(value=>value+1)}/>:<ErpDataTable rows={history} rowKey={item=>item.id} caption="Seguimientos y cierre del MAAR" columns={[
        {key:'fecha',label:'Fecha',render:item=>item.fecha},{key:'tipo',label:'Tipo',render:item=>tiposSeguimientoMaar[item.tipo]||(item.tipo==='CIERRE'?'Cierre':item.tipo)}, {key:'comentario',label:'Comentario',render:item=>item.comentario}, {key:'avance',label:'Avance',render:item=>item.porcentaje_avance===null?'No informado':`${item.porcentaje_avance}%`}, {key:'responsable',label:'Responsable',render:item=>item.responsable||'Sin especificar'},
      ]}/>}
      <EvidenciasMaarPanel key={actual.id} maar={actual} seguimientos={history} disabled={ocupado} onBusy={setOcupado} onUploaded={actualizar}/>
    </section>}
    {modo&&<form className="hse-editor maar-editor" onSubmit={event=>{event.preventDefault();void guardar();}}><fieldset disabled={ocupado}><legend>{modo==='crear'?'Nuevo hallazgo MAAR':modo==='seguimiento'?`Seguimiento de ${objetivo?.codigo}`:modo==='cerrar'?`Cierre de ${objetivo?.codigo}`:`Anulación de ${objetivo?.codigo}`}</legend>
      {modo==='crear'?<ErpFormSection title="Hallazgo y acciones"><div className="hse-grid">
        <ErpField label="Fecha del hallazgo" required><input type="date" value={datos.fecha} onChange={event=>setDatos(current=>({...current,fecha:event.target.value}))}/></ErpField><ErpField label="Proyecto del hallazgo" required><select disabled={cargandoCatalogos||Boolean(errorProyectos)} value={datos.proyecto_id||''} onChange={event=>setDatos(current=>({...current,proyecto_id:Number(event.target.value)}))}><option value="">Seleccionar proyecto</option>{proyectos.filter(item=>item.estado==='ACTIVO').map(item=><option key={item.id} value={item.id}>{item.nombre}</option>)}</select></ErpField>
        <ErpField label="Tipo de hallazgo" required><select value={datos.tipo_hallazgo} onChange={event=>setDatos(current=>({...current,tipo_hallazgo:event.target.value}))}>{Object.entries(tiposHallazgoMaar).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></ErpField><ErpField label="Nivel de riesgo" required><select value={datos.nivel_riesgo} onChange={event=>setDatos(current=>({...current,nivel_riesgo:event.target.value}))}>{Object.entries(riesgosMaar).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></ErpField>
        {personas('Trabajador observado',datos.trabajador_observado_id,id=>setDatos(current=>({...current,trabajador_observado_id:id})),['ACTO_INSEGURO','ACTO_Y_CONDICION'].includes(datos.tipo_hallazgo),erroresCampo.trabajador)}{personas('Supervisor del hallazgo',datos.supervisor_id,id=>setDatos(current=>({...current,supervisor_id:id})))}{personas('Responsable de la acción',datos.responsable_accion_id,id=>setDatos(current=>({...current,responsable_accion_id:id})))}
        <ErpField label="Fecha de compromiso" error={erroresCampo.compromiso}><input id="maar-compromiso" type="date" min={datos.fecha||undefined} value={datos.fecha_compromiso??''} onChange={event=>setDatos(current=>({...current,fecha_compromiso:event.target.value||null}))}/></ErpField>
        <ErpField label="Descripción del hallazgo" required><textarea minLength={2} value={datos.descripcion_hallazgo} onChange={event=>setDatos(current=>({...current,descripcion_hallazgo:event.target.value}))}/></ErpField><ErpField label="Ubicación del hallazgo"><input maxLength={250} value={datos.ubicacion??''} onChange={event=>setDatos(current=>({...current,ubicacion:event.target.value||null}))}/></ErpField>
        <ErpField label="Acción inmediata"><textarea value={datos.accion_inmediata??''} onChange={event=>setDatos(current=>({...current,accion_inmediata:event.target.value||null}))}/></ErpField><ErpField label="Acción correctiva"><textarea value={datos.accion_correctiva??''} onChange={event=>setDatos(current=>({...current,accion_correctiva:event.target.value||null}))}/></ErpField>
      </div></ErpFormSection>:<ErpFormSection title={modo==='seguimiento'?'Seguimiento de acciones':modo==='cerrar'?'Resultado y fecha de cierre':'Motivo de anulación'}><div className="hse-grid">
        {modo!=='anular'&&<ErpField label={modo==='cerrar'?'Fecha de cierre':'Fecha del seguimiento'} required><input type="date" min={objetivo?.fecha} value={fechaAccion} onChange={event=>setFechaAccion(event.target.value)}/></ErpField>}
        {modo==='seguimiento'&&<><ErpField label="Tipo de seguimiento" required><select value={tipoSeguimiento} onChange={event=>setTipoSeguimiento(event.target.value)}>{Object.entries(tiposSeguimientoMaar).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></ErpField><ErpField label="Avance porcentual"><input type="number" min="0" max="100" step="1" value={avance} onChange={event=>setAvance(event.target.value)}/></ErpField>{personas('Responsable del seguimiento',responsable,setResponsable)}</>}
        <ErpField label={modo==='seguimiento'?'Comentario del seguimiento':modo==='cerrar'?'Resultado del cierre':'Motivo de anulación'} required><textarea minLength={2} value={comentario} onChange={event=>setComentario(event.target.value)}/></ErpField>
      </div></ErpFormSection>}
      {(errorProyectos||errorPersonal)&&<ErpState kind="error" title="Algún catálogo no está disponible" description={[errorProyectos,errorPersonal].filter(Boolean).join(' ')} onRetry={()=>{setErrorProyectos('');setErrorPersonal('');setCargandoCatalogos(true);setCatalogoVersion(value=>value+1);}}/>}
      <ErpFormActions><button type="submit" className="erp-button erp-button-primary" disabled={ocupado||(modo==='crear'&&(cargandoCatalogos||Boolean(errorProyectos)))}>{ocupado?'Registrando…':'Revisar operación MAAR'}</button><button type="button" className="erp-button" disabled={ocupado} onClick={cancelar}>Cancelar edición</button></ErpFormActions>
    </fieldset></form>}
  </div>;
}
