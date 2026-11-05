import { useEffect, useRef, useState } from 'react';
import { mensajeApi } from '../api/client';
import { listarCargosHse } from '../api/personalHse';
import type { CargoHse } from '../api/personalHse';
import { listarTiposEpp } from '../api/tiposEpp';
import type { TipoEpp } from '../api/tiposEpp';
import { agregarDetalleMatrizHse, crearMatrizHse, editarDetalleMatrizHse, editarMatrizHse, listarMatricesHse } from '../api/matricesHse';
import type { MatrizDetalle, MatrizDetalleDatos, MatrizHse } from '../api/matricesHse';
import { ErpDataTable } from '../components/erp/ErpDataTable';
import { ErpField, ErpFormActions, ErpFormSection } from '../components/erp/ErpForm';
import { ErpPageHeader, ErpState, ErpStatusBadge } from '../components/erp/ErpFeedback';
import { useErpConfirmation } from '../components/erp/useErpConfirmation';
import { describirVidaUtilEpp as vidaUtil, unidadesVidaUtilEpp as unidades } from '../utils/vidaUtilEpp';
import './MatricesHsePage.css';

interface Linea { clave:number; id?:number; tipo:string; cantidad:string; vida:string; unidad:string; obligatorio:boolean; observacion:string }
const lineaVacia = (clave:number):Linea => ({clave,tipo:'',cantidad:'1',vida:'',unidad:'',obligatorio:true,observacion:''});

export function MatricesHsePage() {
  const [matrices,setMatrices] = useState<MatrizHse[]>([]);
  const [cargos,setCargos] = useState<CargoHse[]>([]);
  const [tipos,setTipos] = useState<TipoEpp[]>([]);
  const [cargando,setCargando] = useState(true);
  const [version,setVersion] = useState(0);
  const [error,setError] = useState('');
  const [mensaje,setMensaje] = useState('');
  const [ocupado,setOcupado] = useState(false);
  const [estado,setEstado] = useState('TODAS');
  const [seleccion,setSeleccion] = useState<number|null>(null);
  const [modo,setModo] = useState<'crear'|'cabecera'|'detalle'|null>(null);
  const [nombre,setNombre] = useState('');
  const [cargo,setCargo] = useState('');
  const [desde,setDesde] = useState('');
  const [hasta,setHasta] = useState('');
  const [observacion,setObservacion] = useState('');
  const [lineas,setLineas] = useState<Linea[]>([]);
  const contador = useRef(0);
  const lock = useRef(false);
  const errorRef = useRef<HTMLDivElement>(null);
  const {request,dialog} = useErpConfirmation();
  const elegida = matrices.find(item=>item.id===seleccion);
  useEffect(()=>{
    let vigente=true;
    Promise.all([listarMatricesHse(),listarCargosHse(),listarTiposEpp()]).then(([lista,catalogo,tiposLista])=>{
      if(vigente){setMatrices(lista);setCargos(catalogo);setTipos(tiposLista);}
    }).catch(e=>{if(vigente)setError(mensajeApi(e,'No se pudieron cargar las matrices y sus catálogos.'));})
      .finally(()=>{if(vigente)setCargando(false);});
    return ()=>{vigente=false;};
  },[version]);
  useEffect(()=>{if(error)errorRef.current?.focus();},[error]);
  function nueva(){
    setModo('crear');setSeleccion(null);setCargo('');setNombre('');setDesde('');setHasta('');setObservacion('');
    setLineas([lineaVacia(++contador.current)]);setError('');setMensaje('');
  }
  function cabecera(item:MatrizHse){
    setModo('cabecera');setNombre(item.nombre);setCargo(String(item.cargo_id));setDesde(item.vigencia_desde??'');setHasta(item.vigencia_hasta??'');setObservacion(item.observacion??'');setError('');
  }
  function detalle(item?:MatrizDetalle){
    setModo('detalle');setError('');
    setLineas([item ? {clave:++contador.current,id:item.id,tipo:String(item.tipo_epp_id),cantidad:String(item.cantidad_requerida),vida:item.vida_util_valor===null?'':String(item.vida_util_valor),unidad:item.vida_util_unidad??'',obligatorio:item.obligatorio,observacion:item.observacion??''} : lineaVacia(++contador.current)]);
  }
  function cambiarLinea(clave:number,cambios:Partial<Linea>){setLineas(actual=>actual.map(item=>item.clave===clave?{...item,...cambios}:item));}
  function aplicar(item:MatrizHse){setMatrices(actual=>actual.some(row=>row.id===item.id) ? actual.map(row=>row.id===item.id ? item : row) : [item,...actual]);setSeleccion(item.id);setModo(null);}
  function datosLinea(item:Linea):MatrizDetalleDatos{return {tipo_epp_id:Number(item.tipo),cantidad_requerida:Number(item.cantidad),vida_util_valor:item.vida ? Number(item.vida) : null,vida_util_unidad:item.unidad||null,obligatorio:item.obligatorio,observacion:item.observacion.trim()||null};}
  async function guardar(){
    if(lock.current || !modo)return;
    setError('');
    if(modo!=='detalle'&&(!nombre.trim()||nombre.trim().length<2||!cargo)){setError('Indica un cargo y un nombre de al menos dos caracteres.');return;}
    if(modo!=='detalle'&&desde&&hasta&&desde>hasta){setError('La vigencia inicial no puede ser posterior a la final.');return;}
    if(modo!=='cabecera'){
      if(!lineas.length||lineas.some(item=>!item.tipo||!Number.isInteger(Number(item.cantidad))||Number(item.cantidad)<=0||Boolean(item.vida)!==Boolean(item.unidad)||(item.vida&&(!Number.isInteger(Number(item.vida))||Number(item.vida)<=0)))){setError('Revisa los tipos y cantidades enteras positivas. La vida útil requiere valor y unidad juntos.');return;}
      if(new Set(lineas.map(item=>item.tipo)).size!==lineas.length){setError('Un tipo EPP no puede repetirse en una matriz.');return;}
    }
    lock.current=true;
    const acepta=await request({title:modo==='crear'?'Crear matriz EPP':modo==='detalle'?'Guardar requisito EPP':'Guardar matriz EPP',confirmLabel:'Confirmar cambios',body:<><p>{modo==='crear'?nombre:elegida?.nombre} · {modo==='crear'?cargos.find(item=>item.id===Number(cargo))?.nombre:elegida?.cargo}.</p>{modo!=='detalle'&&<p>Vigencia: {desde||'Sin inicio'} a {hasta||'Sin fin'}.</p>}{modo!=='cabecera'&&<ul>{lineas.map(item=><li key={item.clave}>{tipos.find(tipo=>tipo.id===Number(item.tipo))?.nombre} · {item.cantidad} · {item.obligatorio?'Obligatorio':'Opcional'} · {item.vida?`${item.vida} ${unidades[item.unidad]}`:'Hereda vida útil general'}</li>)}</ul>}<p>El servidor valida la compatibilidad y los periodos vigentes del cargo.</p></>});
    if(!acepta){lock.current=false;return;}
    setOcupado(true);setMensaje('');
    try{
      const cab={nombre:nombre.trim(),vigencia_desde:desde||null,vigencia_hasta:hasta||null,observacion:observacion.trim()||null};
      const resultado=modo==='crear' ? await crearMatrizHse({...cab,cargo_id:Number(cargo),activo:true,detalles:lineas.map(datosLinea)}) : modo==='cabecera'&&elegida ? await editarMatrizHse(elegida.id,cab) : elegida&&lineas[0].id ? await editarDetalleMatrizHse(lineas[0].id,datosLinea(lineas[0])) : elegida ? await agregarDetalleMatrizHse(elegida.id,datosLinea(lineas[0])) : null;
      if(resultado){aplicar(resultado);setMensaje('Matriz actualizada correctamente.');}
    }catch(e){setError(mensajeApi(e,'No se pudieron guardar los cambios. Los datos permanecen en el formulario.'));}
    finally{lock.current=false;setOcupado(false);}
  }
  async function cambiarEstado(){
    if(!elegida||lock.current)return;
    lock.current=true;
    const acepta=await request({title:elegida.activo?'Desactivar matriz':'Activar matriz',confirmLabel:elegida.activo?'Desactivar':'Activar',destructive:elegida.activo,body:<p>{elegida.nombre} · {elegida.cargo}. {elegida.activo?'Dejará de utilizarse como matriz activa de dotación.':'El servidor comprobará que no se superponga con otra matriz activa del cargo.'}</p>});
    if(!acepta){lock.current=false;return;}
    setOcupado(true);setError('');setMensaje('');
    try{aplicar(await editarMatrizHse(elegida.id,{activo:!elegida.activo}));setMensaje('Estado de la matriz actualizado.');}
    catch(e){setError(mensajeApi(e));}finally{lock.current=false;setOcupado(false);}
  }
  const formularioLinea = (item:Linea) => <div className="matrices-grid">
    <ErpField label="Tipo EPP" required><select disabled={item.id!==undefined} value={item.tipo} onChange={event=>cambiarLinea(item.clave,{tipo:event.target.value})}><option value="">Seleccionar tipo</option>{tipos.filter(tipo=>tipo.activo||String(tipo.id)===item.tipo).filter(tipo=>modo==='crear'||item.id!==undefined||!elegida?.detalles.some(det=>det.tipo_epp_id===tipo.id)).map(tipo=><option key={tipo.id} value={tipo.id}>{tipo.codigo} · {tipo.nombre}{tipo.activo?'':' (inactivo)'}</option>)}</select></ErpField>
    <ErpField label="Cantidad requerida" required><input type="number" min="1" step="1" value={item.cantidad} onChange={event=>cambiarLinea(item.clave,{cantidad:event.target.value})}/></ErpField>
    <ErpField label="Vida útil específica" hint="Deja valor y unidad vacíos para heredar la vida útil general del tipo."><input type="number" min="1" step="1" value={item.vida} onChange={event=>cambiarLinea(item.clave,{vida:event.target.value})}/></ErpField>
    <ErpField label="Unidad de vida útil"><select value={item.unidad} onChange={event=>cambiarLinea(item.clave,{unidad:event.target.value})}><option value="">Heredar del tipo</option>{Object.entries(unidades).map(([valor,texto])=><option key={valor} value={valor}>{texto}</option>)}</select></ErpField>
    <ErpField label="Obligatoriedad"><select value={item.obligatorio?'SI':'NO'} onChange={event=>cambiarLinea(item.clave,{obligatorio:event.target.value==='SI'})}><option value="SI">Obligatorio</option><option value="NO">Opcional</option></select></ErpField>
    <ErpField label="Observación del requisito"><textarea value={item.observacion} onChange={event=>cambiarLinea(item.clave,{observacion:event.target.value})}/></ErpField>
  </div>;
  return <div className="erp-page matrices-page">
    {dialog}<ErpPageHeader title="Matrices EPP" module="HSE" description="Requisitos de protección por cargo, vigencia y vida útil." actions={<><button type="button" className="erp-button" disabled={ocupado||cargando||modo!==null} onClick={()=>{setError('');setCargando(true);setVersion(actual=>actual+1);}}>Actualizar</button><button type="button" className="erp-button erp-button-primary" disabled={ocupado||cargando||modo!==null} onClick={nueva}>Nueva matriz</button></>}/>
    {error&&<div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="No se pudo completar la operación" description={error}/></div>}
    {mensaje&&<p className="erp-success-message" role="status">{mensaje}</p>}
    {cargando?<ErpState kind="loading" title="Cargando matrices y catálogos…"/>:<>
      <section className="erp-card"><ErpField label="Estado de matrices"><select value={estado} disabled={ocupado} onChange={event=>setEstado(event.target.value)}><option value="TODAS">Todas</option><option value="ACTIVAS">Activas</option><option value="INACTIVAS">Inactivas</option></select></ErpField>
        <ErpDataTable rows={matrices.filter(item=>estado==='TODAS'||item.activo===(estado==='ACTIVAS'))} rowKey={item=>item.id} caption="Matrices por cargo" searchText={item=>`${item.nombre} ${item.cargo}`} columns={[
          {key:'nombre',label:'Matriz',render:item=>item.nombre,value:item=>item.nombre},{key:'cargo',label:'Cargo',render:item=>item.cargo,value:item=>item.cargo},
          {key:'vigencia',label:'Vigencia',render:item=>`${item.vigencia_desde||'Sin inicio'} / ${item.vigencia_hasta||'Sin fin'}`},
          {key:'estado',label:'Estado',render:item=><ErpStatusBadge tone={item.activo?'success':'neutral'}>{item.activo?'Activa':'Inactiva'}</ErpStatusBadge>},
          {key:'total',label:'Tipos EPP',render:item=>item.total_detalles},
          {key:'accion',label:'Acciones',render:item=><button type="button" className="erp-button" disabled={ocupado||modo!==null} onClick={()=>{setSeleccion(item.id);setError('');setMensaje('');}}>Ver matriz</button>},
        ]}/>
      </section>
      {elegida&&<section className="erp-card matrices-detail"><ErpPageHeader level={2} title={elegida.nombre} description={elegida.cargo} actions={<><button type="button" className="erp-button" disabled={ocupado||modo!==null} onClick={()=>cabecera(elegida)}>Editar matriz</button><button type="button" className="erp-button" disabled={ocupado||modo!==null} onClick={()=>void cambiarEstado()}>{elegida.activo?'Desactivar':'Activar'}</button><button type="button" className="erp-button" disabled={ocupado||modo!==null} onClick={()=>setSeleccion(null)}>Cerrar detalle</button></>}/>
        {elegida.observacion&&<p>{elegida.observacion}</p>}
        <ErpDataTable rows={elegida.detalles} rowKey={item=>item.id} caption="Requisitos de la matriz" columns={[
          {key:'tipo',label:'Tipo EPP',render:item=>`${item.tipo_epp_codigo} · ${item.tipo_epp}`}, {key:'cantidad',label:'Cantidad',render:item=>item.cantidad_requerida},
          {key:'vida',label:'Vida útil',render:item=>item.vida_util_valor===null?`${vidaUtil(item.vida_util_general_valor,item.vida_util_general_unidad)} (general)`:vidaUtil(item.vida_util_valor,item.vida_util_unidad)},
          {key:'obligatorio',label:'Obligatoriedad',render:item=><ErpStatusBadge tone={item.obligatorio?'warning':'neutral'}>{item.obligatorio?'Obligatorio':'Opcional'}</ErpStatusBadge>},
          {key:'observacion',label:'Observación',render:item=>item.observacion||'—'},
          {key:'accion',label:'Acciones',render:item=><button type="button" className="erp-button" disabled={ocupado||modo!==null} onClick={()=>detalle(item)}>Editar requisito</button>},
        ]}/>
        <button type="button" className="erp-button" disabled={ocupado||modo!==null||!tipos.some(tipo=>tipo.activo&&!elegida.detalles.some(item=>item.tipo_epp_id===tipo.id))} onClick={()=>detalle()}>Agregar requisito</button>
      </section>}
      {modo&&<form className="matrices-editor" onSubmit={event=>{event.preventDefault();void guardar();}}><fieldset disabled={ocupado}><legend>{modo==='crear'?'Nueva matriz EPP':modo==='detalle'?'Requisito EPP':'Editar datos de matriz'}</legend>
        {modo!=='detalle'&&<ErpFormSection title="Datos de matriz"><div className="matrices-grid">
          <ErpField label="Cargo" required><select value={cargo} disabled={modo==='cabecera'} onChange={event=>setCargo(event.target.value)}><option value="">Seleccionar cargo</option>{cargos.filter(item=>item.activo||String(item.id)===cargo).map(item=><option key={item.id} value={item.id}>{item.nombre}{item.activo?'':' (inactivo)'}</option>)}</select></ErpField>
          <ErpField label="Nombre de matriz" required><input minLength={2} maxLength={200} value={nombre} onChange={event=>setNombre(event.target.value)}/></ErpField>
          <ErpField label="Vigencia desde"><input type="date" value={desde} onChange={event=>setDesde(event.target.value)}/></ErpField>
          <ErpField label="Vigencia hasta"><input type="date" value={hasta} onChange={event=>setHasta(event.target.value)}/></ErpField>
          <ErpField label="Observación de matriz"><textarea value={observacion} onChange={event=>setObservacion(event.target.value)}/></ErpField>
        </div></ErpFormSection>}
        {modo!=='cabecera'&&lineas.map((item,index)=><ErpFormSection key={item.clave} title={`Requisito ${index+1}`}>{formularioLinea(item)}{modo==='crear'&&<button type="button" className="erp-button" disabled={lineas.length===1} onClick={()=>setLineas(actual=>actual.filter(linea=>linea.clave!==item.clave))}>Quitar requisito {index+1}</button>}</ErpFormSection>)}
        {modo==='crear'&&<button type="button" className="erp-button" onClick={()=>setLineas(actual=>[...actual,lineaVacia(++contador.current)])}>Agregar otro tipo EPP</button>}
        <ErpFormActions><button type="submit" className="erp-button erp-button-primary" disabled={ocupado}>{ocupado?'Guardando…':'Revisar cambios'}</button><button type="button" className="erp-button" disabled={ocupado} onClick={()=>{setModo(null);setError('');}}>Cancelar edición</button></ErpFormActions>
      </fieldset></form>}
    </>}
  </div>;
}
