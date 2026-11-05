import { useEffect, useRef, useState } from 'react';
import { mensajeApi } from '../api/client';
import { tiposActivosHse } from '../api/activosHse';
import { agregarItemChecklistHse, controlesChecklistHse, crearChecklistHse, editarChecklistHse, editarItemChecklistHse, listarChecklistsHse, obtenerChecklistHse } from '../api/checklistsHse';
import type { ChecklistDatos, ChecklistHse, ChecklistItemDatos, ChecklistItemHse } from '../api/checklistsHse';
import { ProductoInventarioField } from './ProductoInventarioField';
import { ErpDataTable } from './erp/ErpDataTable';
import { ErpField, ErpFormActions, ErpFormSection, ErpOptionalField } from './erp/ErpForm';
import { ErpPageHeader, ErpState, ErpStatusBadge } from './erp/ErpFeedback';
import { useErpConfirmation } from './erp/useErpConfirmation';

interface Linea extends Omit<ChecklistItemDatos,'cantidad_requerida'|'orden'> {clave:number;id?:number;cantidad_requerida:string;orden:string;activo:boolean;producto_label?:string}
const vacia=(clave:number,orden:number):Linea=>({clave,codigo:'',descripcion:'',tipo_control:'CUMPLIMIENTO',producto_id:null,cantidad_requerida:'',unidad:null,orden:String(orden),obligatorio:true,permite_reposicion:false,observacion:null,activo:true});
const transformar=(item:ChecklistItemHse,clave:number):Linea=>({...item,clave,cantidad_requerida:item.cantidad_requerida===null?'':String(item.cantidad_requerida),orden:String(item.orden),producto_label:`${item.producto_codigo??''} · ${item.producto_descripcion??''}`});
const payload=(item:Linea):ChecklistItemDatos=>({codigo:item.codigo.trim(),descripcion:item.descripcion.trim(),tipo_control:item.tipo_control,producto_id:item.producto_id,cantidad_requerida:item.cantidad_requerida===''?null:Number(item.cantidad_requerida),unidad:item.unidad?.trim()||null,orden:Number(item.orden),obligatorio:item.obligatorio,permite_reposicion:item.permite_reposicion,observacion:item.observacion?.trim()||null});
interface Props {onBusy:(value:boolean)=>void;onDirty:(value:boolean)=>void}

export function ChecklistsHsePanel({onBusy,onDirty}:Props){
  const [items,setItems]=useState<ChecklistHse[]>([]);
  const [detalle,setDetalle]=useState<ChecklistHse|null>(null);
  const [cargando,setCargando]=useState(true);
  const [versionCarga,setVersionCarga]=useState(0);
  const [error,setError]=useState('');
  const [aviso,setAviso]=useState('');
  const [ocupado,setOcupado]=useState(false);
  const [filtroTipo,setFiltroTipo]=useState('');
  const [filtroEstado,setFiltroEstado]=useState('TODOS');
  const [modo,setModo]=useState<'crear'|'version'|'cabecera'|'item'|null>(null);
  const [codigo,setCodigo]=useState('');
  const [tipo,setTipo]=useState('BOTIQUIN');
  const [numeroVersion,setNumeroVersion]=useState('');
  const [datos,setDatos]=useState<ChecklistDatos>({nombre:'',vigencia_desde:null,vigencia_hasta:null,observacion:null,activo:true});
  const [lineas,setLineas]=useState<Linea[]>([]);
  const clave=useRef(0);
  const lock=useRef(false);
  const secuencia=useRef(0);
  const errorRef=useRef<HTMLDivElement>(null);
  const {request,dialog}=useErpConfirmation();
  useEffect(()=>{
    let vigente=true;
    void listarChecklistsHse().then(lista=>{if(vigente)setItems(lista);}).catch(e=>{if(vigente)setError(mensajeApi(e));}).finally(()=>{if(vigente)setCargando(false);});
    return()=>{vigente=false;};
  },[versionCarga]);
  useEffect(()=>{if(error)errorRef.current?.focus();},[error]);
  function busy(value:boolean){setOcupado(value);onBusy(value);}
  async function ver(id:number){
    const turno=++secuencia.current;setError('');
    try{const item=await obtenerChecklistHse(id);if(turno===secuencia.current)setDetalle(item);}
    catch(e){if(turno===secuencia.current)setError(mensajeApi(e));}
  }
  function cerrar(){setModo(null);onDirty(false);setError('');}
  function iniciar(next:'crear'|'version'|'cabecera'|'item',item?:ChecklistItemHse){
    setModo(next);onDirty(true);setError('');setAviso('');
    if(next==='crear'){
      setDetalle(null);setCodigo('');setTipo('BOTIQUIN');setNumeroVersion('');setDatos({nombre:'',vigencia_desde:null,vigencia_hasta:null,observacion:null,activo:true});setLineas([vacia(++clave.current,1)]);
    }else if(detalle){
      setCodigo(detalle.codigo);setTipo(detalle.tipo_activo);setNumeroVersion('');setDatos({nombre:detalle.nombre,vigencia_desde:detalle.vigencia_desde,vigencia_hasta:detalle.vigencia_hasta,observacion:detalle.observacion,activo:next==='version'?false:detalle.activo});
      if(next==='version')setLineas(detalle.items.filter(row=>row.activo).map(row=>({...transformar(row,++clave.current),id:undefined})));
      if(next==='item')setLineas([item ? transformar(item,++clave.current) : vacia(++clave.current,Math.max(0,...detalle.items.map(row=>row.orden))+1)]);
    }
  }
  function cambiarLinea(id:number,cambios:Partial<Linea>){setLineas(actual=>actual.map(item=>item.clave===id?{...item,...cambios}:item));}
  async function guardar(){
    if(lock.current||!modo)return;
    setError('');
    if(modo!=='item'&&(!codigo.trim()||datos.nombre.trim().length<2)){setError('Completa código y nombre del checklist.');return;}
    if(modo!=='item'&&datos.vigencia_desde&&datos.vigencia_hasta&&datos.vigencia_desde>datos.vigencia_hasta){setError('La vigencia inicial no puede ser posterior a la final.');return;}
    if(modo!=='cabecera'){
      if(!lineas.length||lineas.some(item=>!item.codigo.trim()||item.descripcion.trim().length<2||!Number.isInteger(Number(item.orden))||Number(item.orden)<=0||(item.cantidad_requerida!==''&&(!Number.isFinite(Number(item.cantidad_requerida))||Number(item.cantidad_requerida)<0))||(item.tipo_control==='CANTIDAD'&&item.cantidad_requerida==='')||(item.permite_reposicion&&(!item.producto_id||Number(item.cantidad_requerida)<=0)))){setError('Revisa códigos, descripciones y órdenes enteros positivos. El control Cantidad exige cantidad; una reposición exige producto y cantidad mayor que cero.');return;}
      if(new Set(lineas.map(item=>item.codigo.trim().toUpperCase())).size!==lineas.length||new Set(lineas.map(item=>Number(item.orden))).size!==lineas.length){setError('Los códigos y órdenes de los ítems no pueden repetirse.');return;}
    }
    lock.current=true;
    const acepta=await request({title:modo==='version'?'Registrar nueva versión de checklist':modo==='item'?'Guardar ítem de checklist':'Guardar checklist HSE',confirmLabel:'Guardar checklist',body:<><p>{codigo} · {datos.nombre} · {tiposActivosHse[tipo]}.</p>{modo!=='item'&&<p>Vigencia: {datos.vigencia_desde||'Sin inicio'} a {datos.vigencia_hasta||'Sin fin'} · {datos.activo?'Activo':'Inactivo'}.</p>}{modo!=='cabecera'&&<ul>{lineas.map(item=><li key={item.clave}>{item.codigo} · {item.descripcion} · {controlesChecklistHse[item.tipo_control]} · Orden {item.orden}{item.permite_reposicion?' · Permite reposición':''}</li>)}</ul>}{modo==='version'&&<p>La versión anterior se conserva. La nueva numeración la calcula el servidor si se deja vacía. Activar esta versión requiere una vigencia compatible.</p>}<p>Las versiones utilizadas en inspecciones mantienen su estructura histórica.</p></>});
    if(!acepta){lock.current=false;return;}
    busy(true);setAviso('');
    try{
      let resultado:ChecklistHse;
      if(modo==='crear'||modo==='version')resultado=await crearChecklistHse({...datos,nombre:datos.nombre.trim(),codigo:codigo.trim(),tipo_activo:tipo,version:numeroVersion ? Number(numeroVersion) : null,items:lineas.map(payload)});
      else if(modo==='cabecera'&&detalle){
        const cambios=Object.fromEntries(Object.entries(datos).filter(([key,value])=>value!==detalle[key as keyof ChecklistDatos]));
        resultado=await editarChecklistHse(detalle.id,cambios);
      }else if(detalle&&lineas[0].id){
        const {codigo:codigoItem,...resto}=payload(lineas[0]);void codigoItem;
        resultado=await editarItemChecklistHse(lineas[0].id,{...resto,activo:lineas[0].activo});
      }else if(detalle)resultado=await agregarItemChecklistHse(detalle.id,payload(lineas[0]));
      else throw new Error('Selecciona un checklist.');
      setItems(actual=>actual.some(item=>item.id===resultado.id)?actual.map(item=>item.id===resultado.id ? resultado : item):[resultado,...actual]);setDetalle(resultado);cerrar();setAviso('Checklist guardado correctamente.');
    }catch(e){setError(mensajeApi(e));}finally{lock.current=false;busy(false);}
  }
  const editorLinea=(item:Linea,index:number)=><ErpFormSection key={item.clave} title={`Ítem ${index+1}`}><div className="hse-grid">
    <ErpField label="Código del ítem" required><input maxLength={50} disabled={item.id!==undefined} value={item.codigo} onChange={event=>cambiarLinea(item.clave,{codigo:event.target.value})}/></ErpField>
    <ErpField label="Descripción del ítem" required><textarea minLength={2} value={item.descripcion} onChange={event=>cambiarLinea(item.clave,{descripcion:event.target.value})}/></ErpField>
    <ErpField label="Tipo de control" required><select value={item.tipo_control} onChange={event=>cambiarLinea(item.clave,{tipo_control:event.target.value})}>{Object.entries(controlesChecklistHse).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></ErpField>
    <ErpField label="Orden del ítem" required><input type="number" min="1" step="1" value={item.orden} onChange={event=>cambiarLinea(item.clave,{orden:event.target.value})}/></ErpField>
    <ErpField label="Cantidad requerida" required={item.tipo_control==='CANTIDAD'||item.permite_reposicion}><input type="number" min="0" step="0.0001" value={item.cantidad_requerida} onChange={event=>cambiarLinea(item.clave,{cantidad_requerida:event.target.value})}/></ErpField>
    <ErpField label="Unidad del control"><input maxLength={30} value={item.unidad??''} onChange={event=>cambiarLinea(item.clave,{unidad:event.target.value||null})}/></ErpField>
    <ErpField label="Obligatoriedad del ítem"><select value={item.obligatorio?'SI':'NO'} onChange={event=>cambiarLinea(item.clave,{obligatorio:event.target.value==='SI'})}><option value="SI">Obligatorio</option><option value="NO">Opcional</option></select></ErpField>
    <ErpField label="Permite reposición"><select value={item.permite_reposicion?'SI':'NO'} onChange={event=>cambiarLinea(item.clave,{permite_reposicion:event.target.value==='SI'})}><option value="NO">No</option><option value="SI">Sí, requiere producto y cantidad</option></select></ErpField>
    {item.id!==undefined&&<ErpField label="Ítem activo"><select value={item.activo?'SI':'NO'} onChange={event=>cambiarLinea(item.clave,{activo:event.target.value==='SI'})}><option value="SI">Sí</option><option value="NO">No</option></select></ErpField>}
    <ErpField label="Observación del ítem"><textarea value={item.observacion??''} onChange={event=>cambiarLinea(item.clave,{observacion:event.target.value||null})}/></ErpField>
  </div><ErpOptionalField label="Vincular producto al control" initiallyOpen={item.producto_id!==null||item.permite_reposicion}><ProductoInventarioField value={item.producto_id} selectedLabel={item.producto_label} onChange={id=>cambiarLinea(item.clave,{producto_id:id})}/></ErpOptionalField>
    {(modo==='crear'||modo==='version')&&<button type="button" className="erp-button" disabled={lineas.length===1} onClick={()=>setLineas(actual=>actual.filter(row=>row.clave!==item.clave))}>Quitar ítem {index+1}</button>}
  </ErpFormSection>;
  return <section className="checklists-hse-panel">{dialog}<ErpPageHeader level={2} title="Checklists HSE" description="Controles, requisitos y versiones para las inspecciones de activos." actions={<><button type="button" className="erp-button" disabled={ocupado||cargando||modo!==null} onClick={()=>{setError('');setCargando(true);setVersionCarga(v=>v+1);}}>Actualizar checklists</button><button type="button" className="erp-button erp-button-primary" disabled={ocupado||cargando||modo!==null} onClick={()=>iniciar('crear')}>Nuevo checklist</button></>}/>
    {error&&<div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="No se pudo completar la operación" description={error}/></div>}{aviso&&<p role="status" className="hse-status">{aviso}</p>}
    {cargando?<ErpState kind="loading" title="Cargando versiones de checklists…"/>:<section className="erp-card"><div className="hse-grid"><ErpField label="Tipo de activo del checklist"><select value={filtroTipo} onChange={event=>setFiltroTipo(event.target.value)}><option value="">Todos</option>{Object.entries(tiposActivosHse).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></ErpField><ErpField label="Estado de versiones"><select value={filtroEstado} onChange={event=>setFiltroEstado(event.target.value)}><option value="TODOS">Todas</option><option value="ACTIVOS">Activas</option><option value="INACTIVOS">Inactivas</option></select></ErpField></div>
      <ErpDataTable rows={items.filter(item=>(!filtroTipo||item.tipo_activo===filtroTipo)&&(filtroEstado==='TODOS'||item.activo===(filtroEstado==='ACTIVOS')))} rowKey={item=>item.id} caption="Versiones de checklists HSE" searchText={item=>`${item.codigo} ${item.nombre} ${item.version}`} columns={[
        {key:'codigo',label:'Código / versión',render:item=>`${item.codigo} · v${item.version}`,value:item=>item.codigo},{key:'nombre',label:'Checklist',render:item=>item.nombre}, {key:'tipo',label:'Tipo de activo',render:item=>tiposActivosHse[item.tipo_activo]??item.tipo_activo},
        {key:'vigencia',label:'Vigencia',render:item=>`${item.vigencia_desde||'Sin inicio'} / ${item.vigencia_hasta||'Sin fin'}`},{key:'estado',label:'Estado',render:item=><ErpStatusBadge tone={item.activo?'success':'neutral'}>{item.activo?'Activo':'Inactivo'}{item.utilizado_en_inspecciones?' · Utilizado':''}</ErpStatusBadge>},
        {key:'items',label:'Ítems activos / total',render:item=>`${item.total_items_activos} / ${item.total_items}`},{key:'accion',label:'Acciones',render:item=><button type="button" className="erp-button" disabled={ocupado||modo!==null} onClick={()=>void ver(item.id)}>Ver checklist</button>},
      ]}/>
    </section>}
    {detalle&&<section className="erp-card checklist-hse-detalle"><ErpPageHeader level={2} title={`${detalle.codigo} · Versión ${detalle.version}`} description={detalle.nombre} actions={<><button type="button" className="erp-button" disabled={ocupado||modo!==null} onClick={()=>iniciar('cabecera')}>Editar checklist</button><button type="button" className="erp-button" disabled={ocupado||modo!==null||detalle.utilizado_en_inspecciones} onClick={()=>iniciar('item')}>Agregar ítem</button><button type="button" className="erp-button" disabled={ocupado||modo!==null} onClick={()=>iniciar('version')}>Preparar nueva versión</button><button type="button" className="erp-button" disabled={ocupado||modo!==null} onClick={()=>{secuencia.current++;setDetalle(null);}}>Cerrar detalle</button></>}/>
      {detalle.utilizado_en_inspecciones&&<p role="status">Esta versión ya fue utilizada. Su estructura y vigencia están protegidas; puedes editar su observación o activación, o preparar otra versión.</p>}
      {detalle.observacion&&<p>{detalle.observacion}</p>}
      <ErpDataTable rows={detalle.items} rowKey={item=>item.id} caption="Controles del checklist" columns={[
        {key:'orden',label:'Orden / código',render:item=>`${item.orden} · ${item.codigo}`},{key:'descripcion',label:'Control',render:item=><>{item.descripcion}<small className="hse-muted">{controlesChecklistHse[item.tipo_control]} · {item.obligatorio?'Obligatorio':'Opcional'}</small></>},
        {key:'producto',label:'Producto',render:item=>item.producto_descripcion?`${item.producto_codigo} · ${item.producto_descripcion}`:'Sin producto'}, {key:'cantidad',label:'Cantidad / unidad',render:item=>`${item.cantidad_requerida??'—'} ${item.unidad||''}`},
        {key:'reposicion',label:'Reposición',render:item=>item.permite_reposicion?'Permitida':'No aplica'}, {key:'estado',label:'Estado',render:item=><ErpStatusBadge tone={item.activo?'success':'neutral'}>{item.activo?'Activo':'Inactivo'}</ErpStatusBadge>},
        {key:'accion',label:'Acciones',render:item=><button type="button" className="erp-button" disabled={ocupado||modo!==null||detalle.utilizado_en_inspecciones} onClick={()=>iniciar('item',item)}>Editar ítem</button>},
      ]}/>
    </section>}
    {modo&&<form className="hse-editor" onSubmit={event=>{event.preventDefault();void guardar();}}><fieldset disabled={ocupado}><legend>{modo==='crear'?'Nuevo checklist HSE':modo==='version'?'Nueva versión de checklist':modo==='cabecera'?'Datos del checklist':'Ítem del checklist'}</legend>
      {modo!=='item'&&<ErpFormSection title="Datos de la versión"><div className="hse-grid">
        <ErpField label="Código del checklist" required><input maxLength={50} disabled={modo!=='crear'} value={codigo} onChange={event=>setCodigo(event.target.value)}/></ErpField>
        <ErpField label="Nombre del checklist" required><input minLength={2} maxLength={200} disabled={modo==='cabecera'&&detalle?.utilizado_en_inspecciones} value={datos.nombre} onChange={event=>setDatos(actual=>({...actual,nombre:event.target.value}))}/></ErpField>
        <ErpField label="Tipo de activo" required><select disabled={modo!=='crear'} value={tipo} onChange={event=>setTipo(event.target.value)}>{Object.entries(tiposActivosHse).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></ErpField>
        {(modo==='crear'||modo==='version')&&<ErpField label="Número de versión" hint="Opcional. Deja vacío para que el backend asigne la siguiente versión."><input type="number" min="1" step="1" value={numeroVersion} onChange={event=>setNumeroVersion(event.target.value)}/></ErpField>}
        <ErpField label="Vigencia desde"><input type="date" disabled={modo==='cabecera'&&detalle?.utilizado_en_inspecciones} value={datos.vigencia_desde??''} onChange={event=>setDatos(actual=>({...actual,vigencia_desde:event.target.value||null}))}/></ErpField>
        <ErpField label="Vigencia hasta"><input type="date" disabled={modo==='cabecera'&&detalle?.utilizado_en_inspecciones} value={datos.vigencia_hasta??''} onChange={event=>setDatos(actual=>({...actual,vigencia_hasta:event.target.value||null}))}/></ErpField>
        <ErpField label="Versión activa"><select value={datos.activo?'SI':'NO'} onChange={event=>setDatos(actual=>({...actual,activo:event.target.value==='SI'}))}><option value="SI">Sí</option><option value="NO">No</option></select></ErpField>
        <ErpField label="Observación del checklist"><textarea value={datos.observacion??''} onChange={event=>setDatos(actual=>({...actual,observacion:event.target.value||null}))}/></ErpField>
      </div>{modo==='version'&&<p>Se copian los ítems activos de la versión anterior. La nueva versión se prepara inactiva para revisión; revisa su vigencia antes de activarla.</p>}</ErpFormSection>}
      {modo!=='cabecera'&&lineas.map(editorLinea)}
      {(modo==='crear'||modo==='version')&&<button type="button" className="erp-button" onClick={()=>setLineas(actual=>[...actual,vacia(++clave.current,Math.max(0,...actual.map(item=>Number(item.orden)||0))+1)])}>Agregar otro ítem</button>}
      <ErpFormActions><button type="submit" className="erp-button erp-button-primary" disabled={ocupado}>{ocupado?'Guardando…':'Revisar checklist'}</button><button type="button" className="erp-button" disabled={ocupado} onClick={cerrar}>Cancelar edición</button></ErpFormActions>
    </fieldset></form>}
  </section>;
}
