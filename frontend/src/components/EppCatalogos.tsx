import { useEffect, useRef, useState } from 'react';
import { mensajeApi } from '../api/client';
import { listarTiposEpp } from '../api/tiposEpp';
import type { TipoEpp } from '../api/tiposEpp';
import { cambiarEstadoProductoEpp, cambiarEstadoTipoEpp, guardarProductoEpp, guardarTipoEpp, listarProductosEpp } from '../api/eppHse';
import type { ProductoEpp, ProductoEppDatos, TipoEppDatos } from '../api/eppHse';
import { describirVidaUtilEpp, unidadesVidaUtilEpp } from '../utils/vidaUtilEpp';
import { formatearCantidad } from '../utils/cantidades';
import { ErpDataTable } from './erp/ErpDataTable';
import { ErpField, ErpFormActions, ErpFormSection } from './erp/ErpForm';
import { ErpPageHeader, ErpState, ErpStatusBadge } from './erp/ErpFeedback';
import { useErpConfirmation } from './erp/useErpConfirmation';

const tipoVacio:TipoEppDatos={codigo:'',nombre:'',categoria:null,vida_util_valor:null,vida_util_unidad:null,factor_riesgo:null,descripcion_riesgo:null,uso:null,especificaciones:null,norma:null};
const productoVacio:ProductoEppDatos={codigo:'',descripcion:'',marca:null,unidad:'UND',tipo_epp_id:0,talla:null,stock_minimo:0};
const datosTipo=(item:TipoEpp):TipoEppDatos=>Object.fromEntries(Object.keys(tipoVacio).map(key=>[key,item[key as keyof TipoEppDatos]])) as unknown as TipoEppDatos;
const datosProducto=(item:ProductoEpp):ProductoEppDatos=>({codigo:item.codigo,descripcion:item.descripcion,marca:item.marca,unidad:item.unidad,tipo_epp_id:item.tipo_epp_id,talla:item.talla,stock_minimo:Number(item.stock_minimo)});
interface Props { modo:'tipos'|'productos'; onBusy:(value:boolean)=>void; onDirty:(value:boolean)=>void }

export function EppCatalogos({modo,onBusy,onDirty}:Props) {
  const [tipos,setTipos]=useState<TipoEpp[]>([]);
  const [productos,setProductos]=useState<ProductoEpp[]>([]);
  const [cargando,setCargando]=useState(true);
  const [version,setVersion]=useState(0);
  const [error,setError]=useState('');
  const [aviso,setAviso]=useState('');
  const [ocupado,setOcupado]=useState(false);
  const [estado,setEstado]=useState('TODOS');
  const [edicion,setEdicion]=useState(false);
  const [originalTipo,setOriginalTipo]=useState<TipoEpp|null>(null);
  const [originalProducto,setOriginalProducto]=useState<ProductoEpp|null>(null);
  const [tipo,setTipo]=useState<TipoEppDatos>(tipoVacio);
  const [producto,setProducto]=useState<ProductoEppDatos>(productoVacio);
  const [vida,setVida]=useState('');
  const [minimo,setMinimo]=useState('0');
  const lock=useRef(false);
  const errorRef=useRef<HTMLDivElement>(null);
  const {request,dialog}=useErpConfirmation();
  useEffect(()=>{
    let vigente=true;
    Promise.all([listarTiposEpp(),modo==='productos'?listarProductosEpp():Promise.resolve([])]).then(([lista,items])=>{if(vigente){setTipos(lista);setProductos(items);}})
      .catch(e=>{if(vigente)setError(mensajeApi(e));}).finally(()=>{if(vigente)setCargando(false);});
    return ()=>{vigente=false;};
  },[modo,version]);
  useEffect(()=>{if(error)errorRef.current?.focus();},[error]);
  function busy(valor:boolean){setOcupado(valor);onBusy(valor);}
  function abrirTipo(item?:TipoEpp){setOriginalTipo(item??null);setTipo(item ? datosTipo(item) : tipoVacio);setVida(item?.vida_util_valor===null||!item?'':String(item.vida_util_valor));setEdicion(true);onDirty(true);setError('');setAviso('');}
  function abrirProducto(item?:ProductoEpp){setOriginalProducto(item??null);setProducto(item ? datosProducto(item) : productoVacio);setMinimo(String(item?.stock_minimo??0));setEdicion(true);onDirty(true);setError('');setAviso('');}
  function cerrar(){setEdicion(false);onDirty(false);setError('');}
  async function guardar(){
    if(lock.current)return;
    setError('');
    if(modo==='tipos'){
      if(!tipo.codigo.trim()||tipo.nombre.trim().length<2){setError('Completa código y nombre del tipo EPP.');return;}
      if(Boolean(vida)!==Boolean(tipo.vida_util_unidad)||(vida&&(!Number.isInteger(Number(vida))||Number(vida)<=0))){setError('La vida útil requiere un valor entero positivo y su unidad, o ambos vacíos.');return;}
    } else if(!producto.codigo.trim()||producto.descripcion.trim().length<2||!producto.unidad.trim()||!producto.tipo_epp_id||!minimo.trim()||!Number.isFinite(Number(minimo))||Number(minimo)<0){setError('Completa código, descripción, unidad, tipo y stock mínimo válido.');return;}
    lock.current=true;
    const acepta=await request({title:modo==='tipos'?'Guardar tipo EPP':'Guardar producto EPP',confirmLabel:'Guardar ficha',body:<><p>{modo==='tipos'?`${tipo.codigo} · ${tipo.nombre}`:`${producto.codigo} · ${producto.descripcion} · ${producto.unidad}`}</p><p>{modo==='tipos'?`Vida útil: ${vida?`${vida} ${unidadesVidaUtilEpp[tipo.vida_util_unidad??'']}`:'Sin definir'}. Las entregas anteriores conservan su vida útil registrada.`:`Tipo: ${tipos.find(item=>item.id===producto.tipo_epp_id)?.nombre}. Stock mínimo: ${minimo}. Guardar la ficha no genera entradas ni ajustes de stock.`}</p></>});
    if(!acepta){lock.current=false;return;}
    busy(true);setAviso('');
    try{
      if(modo==='tipos'){
        const datos={...tipo,codigo:tipo.codigo.trim(),nombre:tipo.nombre.trim(),vida_util_valor:vida ? Number(vida) : null};
        const resultado=await guardarTipoEpp(datos,originalTipo?.id,originalTipo ? datosTipo(originalTipo) : undefined);
        setTipos(actual=>actual.some(item=>item.id===resultado.id)?actual.map(item=>item.id===resultado.id ? resultado : item):[resultado,...actual]);
      } else {
        const datos={...producto,codigo:producto.codigo.trim(),descripcion:producto.descripcion.trim(),unidad:producto.unidad.trim(),stock_minimo:Number(minimo)};
        const resultado=await guardarProductoEpp(datos,originalProducto?.producto_epp_id,originalProducto ? datosProducto(originalProducto) : undefined);
        setProductos(actual=>actual.some(item=>item.producto_epp_id===resultado.producto_epp_id)?actual.map(item=>item.producto_epp_id===resultado.producto_epp_id ? resultado : item):[resultado,...actual]);
      }
      cerrar();setAviso('Ficha guardada correctamente.');
    }catch(e){setError(mensajeApi(e));}finally{lock.current=false;busy(false);}
  }
  async function cambiarEstado(item:TipoEpp|ProductoEpp){
    if(lock.current)return;
    lock.current=true;
    const nombre='nombre' in item ? item.nombre : item.descripcion;
    const acepta=await request({title:item.activo?'Desactivar ficha EPP':'Activar ficha EPP',confirmLabel:item.activo?'Desactivar':'Activar',destructive:item.activo,body:<><p>{nombre}.</p><p>{item.activo?'Dejará de estar disponible para nuevas selecciones. El backend comprobará las dependencias activas.':'El backend validará la ficha y su tipo antes de activarla.'} Los registros históricos permanecen conservados.</p></>});
    if(!acepta){lock.current=false;return;}
    busy(true);setError('');setAviso('');
    try{
      if('nombre' in item){const resultado=await cambiarEstadoTipoEpp(item.id,!item.activo);setTipos(actual=>actual.map(row=>row.id===resultado.id ? resultado : row));}
      else{const resultado=await cambiarEstadoProductoEpp(item.producto_epp_id,!item.activo);setProductos(actual=>actual.map(row=>row.producto_epp_id===resultado.producto_epp_id ? resultado : row));}
      setAviso('Estado actualizado.');
    }catch(e){setError(mensajeApi(e));}finally{lock.current=false;busy(false);}
  }
  const acciones=(item:TipoEpp|ProductoEpp)=><div className="epp-row-actions"><button type="button" className="erp-button" disabled={ocupado||edicion} onClick={()=>'nombre' in item ? abrirTipo(item) : abrirProducto(item)}>Editar ficha</button><button type="button" className="erp-button" disabled={ocupado||edicion} onClick={()=>void cambiarEstado(item)}>{item.activo?'Desactivar':'Activar'}</button></div>;
  const incluye=(activo:boolean)=>estado==='TODOS'||activo===(estado==='ACTIVOS');
  return <section className="epp-catalogos">
    {dialog}<ErpPageHeader level={2} title={modo==='tipos'?'Tipos EPP':'Productos EPP'} description={modo==='tipos'?'Especificaciones y vida útil general.':'Variantes, tallas y stock mínimo. El stock real se consulta al servidor.'} actions={<button type="button" className="erp-button erp-button-primary" disabled={ocupado||cargando||edicion} onClick={()=>modo==='tipos'?abrirTipo():abrirProducto()}>{modo==='tipos'?'Nuevo tipo EPP':'Nuevo producto EPP'}</button>}/>
    {error&&<div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="No se pudo completar la operación" description={error} onRetry={!edicion?()=>{setError('');setCargando(true);setVersion(v=>v+1);}:undefined}/></div>}
    {aviso&&<p className="epp-status" role="status">{aviso}</p>}
    {cargando?<ErpState kind="loading" title="Cargando catálogo EPP…"/>:<>
      <section className="erp-card"><ErpField label="Estado de fichas"><select value={estado} disabled={ocupado} onChange={event=>setEstado(event.target.value)}><option value="TODOS">Todos</option><option value="ACTIVOS">Activos</option><option value="INACTIVOS">Inactivos</option></select></ErpField>
        {modo==='tipos'?<ErpDataTable rows={tipos.filter(item=>incluye(item.activo))} rowKey={item=>item.id} caption="Tipos EPP de la empresa" searchText={item=>`${item.codigo} ${item.nombre} ${item.categoria??''}`} columns={[
          {key:'codigo',label:'Código',render:item=>item.codigo,value:item=>item.codigo},{key:'nombre',label:'Nombre',render:item=>item.nombre,value:item=>item.nombre},
          {key:'vida',label:'Vida útil general',render:item=>describirVidaUtilEpp(item.vida_util_valor,item.vida_util_unidad)},
          {key:'categoria',label:'Categoría',render:item=>item.categoria||'—'},{key:'estado',label:'Estado',render:item=><ErpStatusBadge tone={item.activo?'success':'neutral'}>{item.activo?'Activo':'Inactivo'}</ErpStatusBadge>},
          {key:'acciones',label:'Acciones',render:acciones},
        ]}/>:<ErpDataTable rows={productos.filter(item=>incluye(item.activo))} rowKey={item=>item.producto_epp_id} caption="Productos EPP de la empresa" searchText={item=>`${item.codigo} ${item.descripcion} ${item.tipo_epp} ${item.marca??''} ${item.talla??''}`} columns={[
          {key:'codigo',label:'Código',render:item=>item.codigo,value:item=>item.codigo},{key:'producto',label:'Producto',render:item=><>{item.descripcion}<small className="epp-muted">{item.marca||'Sin marca'} · Talla {item.talla||'—'}</small></>},
          {key:'tipo',label:'Tipo EPP',render:item=>item.tipo_epp},{key:'unidad',label:'Unidad',render:item=>item.unidad},
          {key:'stock',label:'Stock actual / mínimo',render:item=>`${formatearCantidad(item.stock_actual)} / ${formatearCantidad(item.stock_minimo)}`},
          {key:'estado',label:'Estado',render:item=><ErpStatusBadge tone={item.activo?'success':'neutral'}>{item.activo?'Activo':'Inactivo'}</ErpStatusBadge>},{key:'acciones',label:'Acciones',render:acciones},
        ]}/>}</section>
      {edicion&&<form className="epp-editor" onSubmit={event=>{event.preventDefault();void guardar();}}><fieldset disabled={ocupado}><legend>{modo==='tipos'?'Ficha de tipo EPP':'Ficha de producto EPP'}</legend><ErpFormSection title="Datos de la ficha"><div className="epp-grid">
        {modo==='tipos'?<>
          <ErpField label="Código del tipo" required><input maxLength={30} value={tipo.codigo} disabled={originalTipo!==null} onChange={event=>setTipo(actual=>({...actual,codigo:event.target.value}))}/></ErpField>
          <ErpField label="Nombre del tipo" required><input minLength={2} maxLength={150} value={tipo.nombre} onChange={event=>setTipo(actual=>({...actual,nombre:event.target.value}))}/></ErpField>
          <ErpField label="Categoría"><input maxLength={100} value={tipo.categoria??''} onChange={event=>setTipo(actual=>({...actual,categoria:event.target.value||null}))}/></ErpField>
          <ErpField label="Vida útil general"><input type="number" min="1" step="1" value={vida} onChange={event=>setVida(event.target.value)}/></ErpField>
          <ErpField label="Unidad de vida útil"><select value={tipo.vida_util_unidad??''} onChange={event=>setTipo(actual=>({...actual,vida_util_unidad:event.target.value||null}))}><option value="">Sin definir</option>{Object.entries(unidadesVidaUtilEpp).map(([valor,texto])=><option key={valor} value={valor}>{texto}</option>)}</select></ErpField>
          <ErpField label="Factor de riesgo"><input maxLength={150} value={tipo.factor_riesgo??''} onChange={event=>setTipo(actual=>({...actual,factor_riesgo:event.target.value||null}))}/></ErpField>
          <ErpField label="Descripción del riesgo"><textarea value={tipo.descripcion_riesgo??''} onChange={event=>setTipo(actual=>({...actual,descripcion_riesgo:event.target.value||null}))}/></ErpField>
          <ErpField label="Uso"><textarea value={tipo.uso??''} onChange={event=>setTipo(actual=>({...actual,uso:event.target.value||null}))}/></ErpField>
          <ErpField label="Especificaciones"><textarea value={tipo.especificaciones??''} onChange={event=>setTipo(actual=>({...actual,especificaciones:event.target.value||null}))}/></ErpField>
          <ErpField label="Norma"><input maxLength={250} value={tipo.norma??''} onChange={event=>setTipo(actual=>({...actual,norma:event.target.value||null}))}/></ErpField>
        </>:<>
          <ErpField label="Código del producto" required><input maxLength={50} value={producto.codigo} disabled={originalProducto!==null} onChange={event=>setProducto(actual=>({...actual,codigo:event.target.value}))}/></ErpField>
          <ErpField label="Descripción del producto" required><input minLength={2} maxLength={300} value={producto.descripcion} onChange={event=>setProducto(actual=>({...actual,descripcion:event.target.value}))}/></ErpField>
          <ErpField label="Tipo EPP del producto" required><select value={producto.tipo_epp_id||''} onChange={event=>setProducto(actual=>({...actual,tipo_epp_id:Number(event.target.value)}))}><option value="">Seleccionar tipo</option>{tipos.filter(item=>item.activo||item.id===producto.tipo_epp_id).map(item=><option key={item.id} value={item.id}>{item.codigo} · {item.nombre}{item.activo?'':' (inactivo)'}</option>)}</select></ErpField>
          <ErpField label="Unidad" required><input maxLength={30} value={producto.unidad} onChange={event=>setProducto(actual=>({...actual,unidad:event.target.value}))}/></ErpField>
          <ErpField label="Marca"><input maxLength={100} value={producto.marca??''} onChange={event=>setProducto(actual=>({...actual,marca:event.target.value||null}))}/></ErpField>
          <ErpField label="Talla"><input maxLength={30} value={producto.talla??''} onChange={event=>setProducto(actual=>({...actual,talla:event.target.value||null}))}/></ErpField>
          <ErpField label="Stock mínimo" required hint="Umbral de referencia. No modifica las existencias."><input type="number" min="0" step="0.0001" value={minimo} onChange={event=>setMinimo(event.target.value)}/></ErpField>
        </>}
      </div></ErpFormSection><ErpFormActions><button type="submit" className="erp-button erp-button-primary" disabled={ocupado}>{ocupado?'Guardando…':'Revisar ficha'}</button><button type="button" className="erp-button" disabled={ocupado} onClick={cerrar}>Cancelar edición</button></ErpFormActions></fieldset></form>}
    </>}
  </section>;
}
