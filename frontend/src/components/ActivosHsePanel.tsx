import { useEffect, useRef, useState } from 'react';
import { mensajeApi } from '../api/client';
import { asignarActivoHse, cerrarAsignacionHse, crearActivoHse, editarActivoHse, estadosActivosHse, historialActivoHse, listarActivosHse, obtenerActivoHse, tiposActivosHse } from '../api/activosHse';
import type { ActivoHse, ActivoHseCrear, ActivoHseEditar, AsignarHse, HistorialActivoHse } from '../api/activosHse';
import { listarProyectos } from '../api/proyectos';
import type { Proyecto } from '../types/proyecto';
import { listarTrabajadoresHse } from '../api/personalHse';
import type { TrabajadorHse } from '../api/personalHse';
import { ProductoInventarioField } from './ProductoInventarioField';
import { ErpDataTable } from './erp/ErpDataTable';
import { ErpField, ErpFormActions, ErpFormSection, ErpOptionalField } from './erp/ErpForm';
import { ErpPageHeader, ErpState, ErpStatusBadge } from './erp/ErpFeedback';
import { useErpConfirmation } from './erp/useErpConfirmation';

const fechaLocal=()=>new Date(Date.now()-new Date().getTimezoneOffset()*60000).toISOString().slice(0,10);
type DatosEditor=ActivoHseCrear&{estado:string;fecha_baja:string|null;activo:boolean};
const vacio=():DatosEditor=>({codigo:'',tipo:'BOTIQUIN',nombre:'',qr_codigo:null,descripcion:null,marca:null,modelo:null,serie:null,producto_id:null,lote_origen_id:null,fecha_alta:fechaLocal(),observacion:null,estado:'OPERATIVO',fecha_baja:null,activo:true});
const asignacionVacia=():AsignarHse=>({proyecto_id:null,responsable_trabajador_id:null,ubicacion:null,fecha_desde:fechaLocal(),motivo:null,observacion:null});
interface Props {onBusy:(value:boolean)=>void;onDirty:(value:boolean)=>void}

export function ActivosHsePanel({onBusy,onDirty}:Props){
  const [items,setItems]=useState<ActivoHse[]>([]);
  const [seleccion,setSeleccion]=useState<ActivoHse|null>(null);
  const [historial,setHistorial]=useState<HistorialActivoHse|null>(null);
  const [proyectos,setProyectos]=useState<Proyecto[]>([]);
  const [trabajadores,setTrabajadores]=useState<TrabajadorHse[]>([]);
  const [errorCatalogos,setErrorCatalogos]=useState('');
  const [errorHistorial,setErrorHistorial]=useState('');
  const [cargando,setCargando]=useState(true);
  const [cargandoDetalle,setCargandoDetalle]=useState(false);
  const [version,setVersion]=useState(0);
  const [error,setError]=useState('');
  const [aviso,setAviso]=useState('');
  const [ocupado,setOcupado]=useState(false);
  const [tipoFiltro,setTipoFiltro]=useState('');
  const [estadoFiltro,setEstadoFiltro]=useState('');
  const [activosFiltro,setActivosFiltro]=useState('TODOS');
  const [modo,setModo]=useState<'crear'|'editar'|'asignar'|'cerrar'|null>(null);
  const [datos,setDatos]=useState<DatosEditor>(vacio);
  const [asignacion,setAsignacion]=useState<AsignarHse>(asignacionVacia);
  const lock=useRef(false);
  const secuencia=useRef(0);
  const errorRef=useRef<HTMLDivElement>(null);
  const {request,dialog}=useErpConfirmation();
  useEffect(()=>{
    let vigente=true;
    void listarActivosHse().then(lista=>{if(vigente)setItems(lista);}).catch(e=>{if(vigente)setError(mensajeApi(e));}).finally(()=>{if(vigente)setCargando(false);});
    return()=>{vigente=false;};
  },[version]);
  useEffect(()=>{if(error)errorRef.current?.focus();},[error]);
  function busy(value:boolean){setOcupado(value);onBusy(value);}
  async function detalle(id:number){
    const turno=++secuencia.current;setSeleccion(null);setHistorial(null);setErrorHistorial('');setCargandoDetalle(true);setError('');
    const [activo,history]=await Promise.allSettled([obtenerActivoHse(id),historialActivoHse(id)]);
    if(turno!==secuencia.current)return;
    if(activo.status==='fulfilled')setSeleccion(activo.value);else setError(mensajeApi(activo.reason));
    if(history.status==='fulfilled')setHistorial(history.value);else setErrorHistorial(mensajeApi(history.reason));
    setCargandoDetalle(false);
  }
  function cerrarEditor(){setModo(null);onDirty(false);setError('');}
  async function abrir(next:'crear'|'editar'|'asignar'|'cerrar'){
    setError('');setAviso('');setModo(next);onDirty(true);
    if(next==='crear')setDatos(vacio());
    if(next==='editar'&&seleccion)setDatos({...seleccion});
    if(next==='asignar'||next==='cerrar'){
      setAsignacion(asignacionVacia());
      if(next==='asignar'){
        setErrorCatalogos('');
        const [obras,personal]=await Promise.allSettled([listarProyectos({soloActivos:true}),listarTrabajadoresHse()]);
        if(obras.status==='fulfilled')setProyectos(obras.value);else setErrorCatalogos(mensajeApi(obras.reason));
        if(personal.status==='fulfilled')setTrabajadores(personal.value);else setErrorCatalogos(actual=>[actual,mensajeApi(personal.reason)].filter(Boolean).join(' '));
      }
    }
  }
  async function guardar(){
    if(lock.current||!modo)return;
    setError('');
    if((modo==='crear'||modo==='editar')&&(!datos.codigo.trim()||datos.nombre.trim().length<2)){setError('Completa el código y nombre del activo.');return;}
    if(modo==='editar'&&datos.estado==='BAJA'&&!datos.fecha_baja){setError('Un activo en baja requiere fecha de baja.');return;}
    if(modo==='editar'&&datos.fecha_alta&&datos.fecha_baja&&datos.fecha_alta>datos.fecha_baja){setError('La fecha de baja no puede ser anterior al alta.');return;}
    if((modo==='asignar'||modo==='cerrar')&&!asignacion.fecha_desde){setError('Indica la fecha de la operación.');return;}
    if(modo==='asignar'&&!asignacion.proyecto_id&&!asignacion.responsable_trabajador_id&&!asignacion.ubicacion?.trim()){setError('Indica al menos proyecto, responsable o ubicación.');return;}
    lock.current=true;
    const acepta=await request({title:modo==='crear'?'Registrar activo HSE':modo==='editar'?'Guardar activo HSE':modo==='asignar'?'Asignar o trasladar activo HSE':'Cerrar asignación HSE',confirmLabel:'Confirmar operación',destructive:modo==='cerrar'||(modo==='editar'&&datos.estado==='BAJA'),body:<><p>{modo==='crear'?datos.codigo:seleccion?.codigo} · {modo==='crear'?datos.nombre:seleccion?.nombre}.</p>{modo==='crear'||modo==='editar'?<><p>Tipo: {tiposActivosHse[datos.tipo]??datos.tipo} · Estado: {estadosActivosHse[datos.estado]??datos.estado}.</p>{datos.estado==='BAJA'&&<p>La baja del {datos.fecha_baja} desactivará el activo y cerrará su asignación vigente según el contrato del backend.</p>}<p>Esta operación mantiene la trazabilidad y no genera ajustes de inventario.</p></>:<><p>Fecha: {asignacion.fecha_desde} · Motivo: {asignacion.motivo||'Predeterminado por el backend'}.</p>{seleccion?.asignacion_actual&&<p>Asignación vigente: {seleccion.asignacion_actual.proyecto||'Sin proyecto'} · {seleccion.asignacion_actual.responsable||'Sin responsable'} · {seleccion.asignacion_actual.ubicacion||'Sin ubicación'}.</p>}{modo==='asignar'?<p>Nuevo destino: {proyectos.find(item=>item.id===asignacion.proyecto_id)?.nombre||'Sin proyecto'} · {trabajadores.find(item=>item.id===asignacion.responsable_trabajador_id)?.nombre_completo||'Sin responsable'} · {asignacion.ubicacion||'Sin ubicación'}. Si hay una asignación vigente, el backend la cerrará en la fecha del traslado.</p>:<p>Se cerrará la asignación vigente sin crear otro destino.</p>}</>}</>});
    if(!acepta){lock.current=false;return;}
    busy(true);setAviso('');
    try{
      let resultado:ActivoHse;
      if(modo==='crear'){
        const {estado:estadoInicial,fecha_baja:fechaBaja,activo:habilitado,...crear}=datos;
        void estadoInicial;void fechaBaja;void habilitado;
        resultado=await crearActivoHse({...crear,codigo:crear.codigo.trim(),nombre:crear.nombre.trim()});
      }else if(modo==='editar'&&seleccion){
        const campos:Array<keyof ActivoHseEditar>=['nombre','qr_codigo','descripcion','marca','modelo','serie','estado','fecha_baja','observacion','activo'];
        const cambios=Object.fromEntries(campos.filter(key=>datos[key]!==seleccion[key]).map(key=>[key,datos[key]]));
        resultado=await editarActivoHse(seleccion.id,cambios);
      }else if(modo==='asignar'&&seleccion)resultado=await asignarActivoHse(seleccion.id,asignacion);
      else if(seleccion)resultado=await cerrarAsignacionHse(seleccion.id,{fecha_hasta:asignacion.fecha_desde,motivo:asignacion.motivo,observacion:asignacion.observacion});
      else throw new Error('Selecciona un activo.');
      setItems(actual=>actual.some(item=>item.id===resultado.id)?actual.map(item=>item.id===resultado.id ? resultado : item):[resultado,...actual]);
      cerrarEditor();setAviso('Operación registrada correctamente.');await detalle(resultado.id);
    }catch(e){setError(mensajeApi(e));}finally{lock.current=false;busy(false);}
  }
  return <section className="activos-hse-panel">{dialog}<ErpPageHeader level={2} title="Activos HSE" description="Extintores, botiquines y kits con ubicación, responsable e historial." actions={<><button type="button" className="erp-button" disabled={ocupado||cargando||modo!==null} onClick={()=>{setError('');setCargando(true);setVersion(v=>v+1);}}>Actualizar activos</button><button type="button" className="erp-button erp-button-primary" disabled={ocupado||cargando||modo!==null} onClick={()=>void abrir('crear')}>Nuevo activo</button></>}/>
    {error&&<div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="No se pudo completar la operación" description={error}/></div>}{aviso&&<p className="hse-status" role="status">{aviso}</p>}
    {cargando?<ErpState kind="loading" title="Cargando activos autorizados…"/>:<section className="erp-card"><div className="hse-grid">
      <ErpField label="Tipo de activo"><select value={tipoFiltro} onChange={event=>setTipoFiltro(event.target.value)}><option value="">Todos</option>{Object.entries(tiposActivosHse).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></ErpField>
      <ErpField label="Estado del activo"><select value={estadoFiltro} onChange={event=>setEstadoFiltro(event.target.value)}><option value="">Todos</option>{Object.entries(estadosActivosHse).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></ErpField>
      <ErpField label="Vigencia de fichas"><select value={activosFiltro} onChange={event=>setActivosFiltro(event.target.value)}><option value="TODOS">Todas</option><option value="ACTIVOS">Activas</option><option value="INACTIVOS">Inactivas</option></select></ErpField>
    </div><ErpDataTable rows={items.filter(item=>(!tipoFiltro||item.tipo===tipoFiltro)&&(!estadoFiltro||item.estado===estadoFiltro)&&(activosFiltro==='TODOS'||item.activo===(activosFiltro==='ACTIVOS')))} rowKey={item=>item.id} caption="Activos HSE de la empresa" searchText={item=>`${item.codigo} ${item.nombre} ${item.qr_codigo||''} ${item.serie||''} ${item.asignacion_actual?.ubicacion||''} ${item.asignacion_actual?.proyecto||''}`} columns={[
      {key:'codigo',label:'Código / activo',render:item=><>{item.codigo}<small className="hse-muted">{item.nombre}</small></>,value:item=>item.codigo},
      {key:'tipo',label:'Tipo',render:item=>tiposActivosHse[item.tipo]??item.tipo},{key:'estado',label:'Estado',render:item=><ErpStatusBadge tone={item.estado==='OPERATIVO'?'success':item.estado==='BAJA'?'danger':'warning'}>{estadosActivosHse[item.estado]??item.estado}{item.activo?'':' · Inactivo'}</ErpStatusBadge>},
      {key:'destino',label:'Asignación actual',render:item=>item.asignacion_actual?<>{item.asignacion_actual.proyecto||'Sin proyecto'}<small className="hse-muted">{item.asignacion_actual.responsable||'Sin responsable'} · {item.asignacion_actual.ubicacion||'Sin ubicación'}</small></>:'Sin asignación'},
      {key:'accion',label:'Acciones',render:item=><button type="button" className="erp-button" disabled={ocupado||modo!==null} onClick={()=>void detalle(item.id)}>Ver activo</button>},
    ]}/></section>}
    {cargandoDetalle&&<ErpState kind="loading" title="Cargando ficha e historial…"/>}
    {seleccion&&!cargandoDetalle&&<section className="erp-card activo-hse-detalle"><ErpPageHeader level={2} title={`${seleccion.codigo} · ${seleccion.nombre}`} description={`${tiposActivosHse[seleccion.tipo]} · QR: ${seleccion.qr_codigo||'Sin QR'}`} actions={<><button type="button" className="erp-button" disabled={ocupado||modo!==null} onClick={()=>void abrir('editar')}>Editar activo</button><button type="button" className="erp-button" disabled={ocupado||modo!==null||!seleccion.activo} onClick={()=>void abrir('asignar')}>{seleccion.asignacion_actual?'Trasladar':'Asignar'}</button><button type="button" className="erp-button" disabled={ocupado||modo!==null||!seleccion.asignacion_actual} onClick={()=>void abrir('cerrar')}>Cerrar asignación</button><button type="button" className="erp-button" disabled={ocupado||modo!==null} onClick={()=>{secuencia.current++;setSeleccion(null);setHistorial(null);}}>Cerrar detalle</button></>}/>
      <dl className="hse-ficha"><div><dt>Marca / modelo / serie</dt><dd>{seleccion.marca||'—'} / {seleccion.modelo||'—'} / {seleccion.serie||'—'}</dd></div><div><dt>Alta / baja</dt><dd>{seleccion.fecha_alta||'Sin fecha'} / {seleccion.fecha_baja||'Sin baja'}</dd></div><div><dt>Origen de inventario</dt><dd>Producto {seleccion.producto_id??'sin vincular'} · Lote {seleccion.lote_origen_id??'sin vincular'}</dd></div><div><dt>Descripción</dt><dd>{seleccion.descripcion||'—'}</dd></div><div><dt>Observación</dt><dd>{seleccion.observacion||'—'}</dd></div></dl>
      {errorHistorial&&<ErpState kind="error" title="Historial no disponible" description={errorHistorial} onRetry={()=>void detalle(seleccion.id)}/>}
      {historial&&<ErpDataTable rows={historial.historial} rowKey={item=>item.id} caption={`Historial de asignaciones HSE · ${historial.total_asignaciones} registros`} columns={[
        {key:'proyecto',label:'Proyecto',render:item=>item.proyecto||'Sin proyecto'}, {key:'responsable',label:'Responsable',render:item=>item.responsable||'Sin responsable'}, {key:'ubicacion',label:'Ubicación',render:item=>item.ubicacion||'—'},
        {key:'fechas',label:'Desde / hasta',render:item=>`${item.fecha_desde} / ${item.fecha_hasta||'Vigente'}`}, {key:'motivo',label:'Motivo',render:item=>item.motivo||'—'}, {key:'observacion',label:'Observación',render:item=>item.observacion||'—'},
      ]}/>}
    </section>}
    {modo&&<form className="hse-editor" onSubmit={event=>{event.preventDefault();void guardar();}}><fieldset disabled={ocupado}><legend>{modo==='crear'?'Nuevo activo HSE':modo==='editar'?'Editar ficha de activo':modo==='asignar'?'Asignación o traslado HSE':'Cerrar asignación vigente'}</legend><ErpFormSection title={modo==='crear'||modo==='editar'?'Datos del activo':'Destino y fechas'}>
      {modo==='crear'||modo==='editar'?<><div className="hse-grid">
        <ErpField label="Código del activo" required><input maxLength={50} disabled={modo==='editar'} value={datos.codigo} onChange={event=>setDatos(actual=>({...actual,codigo:event.target.value}))}/></ErpField>
        <ErpField label="Tipo del activo" required><select disabled={modo==='editar'} value={datos.tipo} onChange={event=>setDatos(actual=>({...actual,tipo:event.target.value}))}>{Object.entries(tiposActivosHse).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></ErpField>
        <ErpField label="Nombre del activo" required><input minLength={2} maxLength={150} value={datos.nombre} onChange={event=>setDatos(actual=>({...actual,nombre:event.target.value}))}/></ErpField>
        <ErpField label="Código QR" hint="Si se deja vacío, el backend utiliza el código del activo."><input maxLength={100} value={datos.qr_codigo??''} onChange={event=>setDatos(actual=>({...actual,qr_codigo:event.target.value||null}))}/></ErpField>
        <ErpField label="Marca"><input maxLength={100} value={datos.marca??''} onChange={event=>setDatos(actual=>({...actual,marca:event.target.value||null}))}/></ErpField>
        <ErpField label="Modelo"><input maxLength={100} value={datos.modelo??''} onChange={event=>setDatos(actual=>({...actual,modelo:event.target.value||null}))}/></ErpField>
        <ErpField label="Serie"><input maxLength={100} value={datos.serie??''} onChange={event=>setDatos(actual=>({...actual,serie:event.target.value||null}))}/></ErpField>
        <ErpField label="Fecha de alta"><input type="date" disabled={modo==='editar'} value={datos.fecha_alta??''} onChange={event=>setDatos(actual=>({...actual,fecha_alta:event.target.value||null}))}/></ErpField>
        {modo==='editar'&&<><ErpField label="Estado operativo"><select value={datos.estado} onChange={event=>setDatos(actual=>({...actual,estado:event.target.value}))}>{Object.entries(estadosActivosHse).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></ErpField><ErpField label="Fecha de baja" hint="Obligatoria en estado Baja. Para reactivar, cambia el estado y retira la fecha de baja."><input type="date" value={datos.fecha_baja??''} onChange={event=>setDatos(actual=>({...actual,fecha_baja:event.target.value||null}))}/></ErpField><ErpField label="Ficha activa"><select value={datos.activo?'SI':'NO'} onChange={event=>setDatos(actual=>({...actual,activo:event.target.value==='SI'}))}><option value="SI">Sí</option><option value="NO">No</option></select></ErpField></>}
        <ErpField label="Descripción del activo"><textarea value={datos.descripcion??''} onChange={event=>setDatos(actual=>({...actual,descripcion:event.target.value||null}))}/></ErpField>
        <ErpField label="Observación del activo"><textarea value={datos.observacion??''} onChange={event=>setDatos(actual=>({...actual,observacion:event.target.value||null}))}/></ErpField>
      </div>{modo==='crear'&&<ErpOptionalField label="Vincular origen de inventario"><ProductoInventarioField value={datos.producto_id} onChange={id=>setDatos(actual=>({...actual,producto_id:id}))}/><ErpField label="Número de lote de origen" hint="Opcional. El backend valida el lote y su relación con el producto; si solo indicas lote, obtiene el producto de origen."><input type="number" min="1" step="1" value={datos.lote_origen_id??''} onChange={event=>setDatos(actual=>({...actual,lote_origen_id:event.target.value ? Number(event.target.value) : null}))}/></ErpField></ErpOptionalField>}</>:<><div className="hse-grid">
        {modo==='asignar'&&<><ErpField label="Proyecto destino"><select value={asignacion.proyecto_id??''} onChange={event=>setAsignacion(actual=>({...actual,proyecto_id:event.target.value ? Number(event.target.value) : null}))}><option value="">Sin proyecto</option>{proyectos.map(item=><option key={item.id} value={item.id}>{item.nombre}</option>)}</select></ErpField><ErpField label="Responsable del activo"><select value={asignacion.responsable_trabajador_id??''} onChange={event=>setAsignacion(actual=>({...actual,responsable_trabajador_id:event.target.value ? Number(event.target.value) : null}))}><option value="">Sin responsable</option>{trabajadores.filter(item=>item.activo).map(item=><option key={item.id} value={item.id}>{item.nombre_completo}</option>)}</select></ErpField><ErpField label="Ubicación destino"><input maxLength={250} value={asignacion.ubicacion??''} onChange={event=>setAsignacion(actual=>({...actual,ubicacion:event.target.value||null}))}/></ErpField></>}
        <ErpField label={modo==='cerrar'?'Fecha de cierre':'Fecha de asignación o traslado'} required><input type="date" value={asignacion.fecha_desde} onChange={event=>setAsignacion(actual=>({...actual,fecha_desde:event.target.value}))}/></ErpField>
        <ErpField label="Motivo de la operación"><input maxLength={150} value={asignacion.motivo??''} onChange={event=>setAsignacion(actual=>({...actual,motivo:event.target.value||null}))}/></ErpField>
        <ErpField label="Observación de la operación"><textarea value={asignacion.observacion??''} onChange={event=>setAsignacion(actual=>({...actual,observacion:event.target.value||null}))}/></ErpField>
      </div>{errorCatalogos&&modo==='asignar'&&<ErpState kind="error" title="Algún catálogo de destino no está disponible" description={errorCatalogos}/>}</>}
    </ErpFormSection><ErpFormActions><button type="submit" className="erp-button erp-button-primary" disabled={ocupado}>{ocupado?'Guardando…':'Revisar operación'}</button><button type="button" className="erp-button" disabled={ocupado} onClick={cerrarEditor}>Cancelar edición</button></ErpFormActions></fieldset></form>}
  </section>;
}
