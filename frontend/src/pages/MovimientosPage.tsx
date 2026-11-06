import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
import { listarMovimientos, listarProveedoresMovimiento } from '../api/movimientos';
import { listarProyectos } from '../api/proyectos';
import { anularMovimiento } from '../api/anulaciones';
import { mensajeApi } from '../api/client';
import type { MovimientoFiltros, MovimientoListado, MovimientoProveedor, MovimientoResumen } from '../types/movimiento';
import type { Proyecto } from '../types/proyecto';
import { ErpField, ErpFormActions } from '../components/erp/ErpForm';
import { ErpDataTable, ErpPagination } from '../components/erp/ErpDataTable';
import { DetalleMovimientoPanel } from '../components/DetalleMovimientoPanel';
import { ErpConfirmationDialog, ErpPageHeader, ErpState, ErpStatusBadge } from '../components/erp/ErpFeedback';
import './MovimientosPage.css';
import { descargarCsv, leerTodasLasPaginas } from '../utils/exportarCsv';

const tipos=['APERTURA','COMPRA','ENTREGA','DEVOLUCION','AJUSTE_POSITIVO','AJUSTE_NEGATIVO'];
const etiqueta=(value:string)=>value.replaceAll('_',' ').toLocaleLowerCase('es');
const numero=(value:number|string|null)=>value===null?'—':Number(value).toLocaleString('es-PE',{maximumFractionDigits:4});
const costo=(value:number|string|null)=>value===null?'—':Number(value).toLocaleString('es-PE',{minimumFractionDigits:2,maximumFractionDigits:4});
const documento=(item:MovimientoResumen)=>[item.tipo_documento,item.numero_documento].filter(Boolean).join(' ')||(item.tipo==='ENTREGA'?`Entrega #${item.id}`:'Sin documento');

export function MovimientosPage(){
  const [params,setParams]=useSearchParams();
  const [filtersOpen,setFiltersOpen]=useState(false);
  const query=params.toString();
  const page=Number(params.get('pagina')||1);
  const pagina=Number.isSafeInteger(page)&&page>0?page:1;
  const detalleId=Number(params.get('detalle'));
  const [listado,setListado]=useState<{key:string;data:MovimientoListado|null;error:string}>({key:'',data:null,error:''});
  const [version,setVersion]=useState(0);
  const [catalogos,setCatalogos]=useState<{proyectos:Proyecto[];proveedores:MovimientoProveedor[];error:string;loaded:boolean}>({proyectos:[],proveedores:[],error:'',loaded:false});
  const [catalogoVersion,setCatalogoVersion]=useState(0);
  const [pendiente,setPendiente]=useState<MovimientoResumen|null>(null);
  const [motivo,setMotivo]=useState('');
  const [guardando,setGuardando]=useState(false);
  const [error,setError]=useState('');
  const [aviso,setAviso]=useState('');
  const [exportando,setExportando]=useState(false);
  const lock=useRef(false);
  const form=useRef<HTMLFormElement>(null);
  const key=JSON.stringify([query,version]);
  const vigente=listado.key===key;
  const cargando=!vigente;
  const datos=vigente ? listado.data : null;
  const ultimaPagina=useRef(pagina);
  useEffect(()=>{
    if(!datos||ultimaPagina.current===datos.pagina)return;
    ultimaPagina.current=datos.pagina;
    if(window.matchMedia('(max-width:768px)').matches)document.getElementById('movimientos-resultados')?.scrollIntoView({block:'start'});
  },[datos]);
  useEffect(()=>{
    const controller=new AbortController();let activo=true;
    const q=new URLSearchParams(query);
    const filtros:MovimientoFiltros={pagina,limite:20,buscar:q.get('buscar')||undefined,tipo:q.get('tipo')||undefined,proyecto_id:q.has('proyecto_id')?Number(q.get('proyecto_id')):undefined,proveedor_id:q.has('proveedor_id')?Number(q.get('proveedor_id')):undefined,fecha_desde:q.get('fecha_desde')||undefined,fecha_hasta:q.get('fecha_hasta')||undefined};
    void listarMovimientos(filtros,controller.signal).then(data=>{if(activo)setListado({key,data,error:''});}).catch(e=>{if(activo)setListado({key,data:null,error:mensajeApi(e,'No se pudieron cargar los movimientos.')});});
    return()=>{activo=false;controller.abort();};
  },[query,pagina,key]);
  useEffect(()=>{
    let activo=true;
    void Promise.all([listarProyectos({soloActivos:false}),listarProveedoresMovimiento()]).then(([proyectos,proveedores])=>{if(activo)setCatalogos({proyectos,proveedores,error:'',loaded:true});}).catch(e=>{if(activo)setCatalogos({proyectos:[],proveedores:[],error:mensajeApi(e,'No se pudieron cargar los filtros de proyectos y proveedores.'),loaded:true});});
    return()=>{activo=false;};
  },[catalogoVersion]);
  function filtrar(event:FormEvent<HTMLFormElement>){
    event.preventDefault();const values=new FormData(event.currentTarget);
    const desde=String(values.get('fecha_desde')||''),hasta=String(values.get('fecha_hasta')||'');
    if(desde&&hasta&&desde>hasta){setError('La fecha inicial no puede ser posterior a la fecha final.');return;}
    const next=new URLSearchParams();for(const name of ['buscar','tipo','proyecto_id','proveedor_id','fecha_desde','fecha_hasta']){const value=String(values.get(name)||'').trim();if(value)next.set(name,value);}
    setError('');setParams(next);if(next.toString()===query)setVersion(v=>v+1);
  }
  // Kardex export: every page for the active URL filters, values exactly as returned by the server.
  async function exportar(){
    if(exportando)return;setExportando(true);setError('');setAviso('');
    const q=new URLSearchParams(query);
    const base:MovimientoFiltros={buscar:q.get('buscar')||undefined,tipo:q.get('tipo')||undefined,proyecto_id:q.has('proyecto_id')?Number(q.get('proyecto_id')):undefined,proveedor_id:q.has('proveedor_id')?Number(q.get('proveedor_id')):undefined,fecha_desde:q.get('fecha_desde')||undefined,fecha_hasta:q.get('fecha_hasta')||undefined};
    try{
      const items=await leerTodasLasPaginas((p,limite)=>listarMovimientos({...base,pagina:p,limite}));
      descargarCsv(`kardex-movimientos-${new Date().toISOString().slice(0,10)}.csv`,[['Movimiento','Detalle','Fecha','Tipo','Estado','Almacén','Proyecto','Proveedor','Documento','Código','Descripción','Unidad','Cantidad','Costo unitario','Costo total','Valorización','Usuario'],
        ...items.map(i=>[i.id,i.detalle_id,i.fecha,i.tipo,i.estado,i.almacen_codigo,i.proyecto,i.proveedor,documento(i),i.codigo,i.descripcion,i.unidad,i.cantidad,i.costo_unitario,i.costo_total,i.metodo_valorizacion,i.usuario_nombre||i.usuario])]);
      setAviso(`Exportación generada: ${items.length.toLocaleString('es-PE')} detalles.`);
    }catch(e){setError(mensajeApi(e,'No se pudo generar la exportación.'));}
    finally{setExportando(false);}
  }
  function irPagina(next:number){const values=new URLSearchParams(params);if(next===1)values.delete('pagina');else values.set('pagina',String(next));setParams(values);}
  async function anular(){
    if(!pendiente||lock.current)return;
    if(!form.current?.reportValidity())return;
    if(!motivo.trim()){setError('Escribe el motivo de la anulación.');return;}
    lock.current=true;setGuardando(true);setError('');setAviso('');
    try{
      await anularMovimiento(pendiente.id,motivo.trim());
      setAviso(`Movimiento #${pendiente.id} anulado correctamente. El listado se está actualizando.`);
      setPendiente(null);setMotivo('');setVersion(v=>v+1);
    }catch(e){setError(mensajeApi(e,'No se confirmó la anulación. Actualiza el listado antes de reintentar.'));}
    finally{lock.current=false;setGuardando(false);}
  }
  return <section className="movimientos-page erp-page">
    <ErpPageHeader title="Movimientos" description="Trazabilidad de ingresos, salidas y ajustes. Una fila por detalle del movimiento." actions={<><button type="button" className="erp-button" disabled={cargando||guardando} onClick={()=>setVersion(v=>v+1)} aria-label="Actualizar movimientos">Actualizar</button><button type="button" className="erp-button" disabled={cargando||guardando||exportando||!datos?.total} onClick={()=>void exportar()}>{exportando?'Exportando…':'Exportar CSV (Excel)'}</button></>}/>
    <button type="button" className="erp-button erp-mobile-filter-toggle" aria-expanded={filtersOpen} aria-controls="movimientos-filtros" onClick={()=>setFiltersOpen(!filtersOpen)}>Filtros y búsqueda · {['buscar','tipo','proyecto_id','proveedor_id','fecha_desde','fecha_hasta'].filter(name=>params.has(name)).length} activos</button>
    <form key={query} id="movimientos-filtros" data-open={filtersOpen} className="erp-filter-bar movimientos-filtros erp-responsive-filters" onSubmit={filtrar}>
      <ErpField label="Buscar movimientos"><input name="buscar" type="search" maxLength={100} placeholder="Documento, producto, motivo o usuario" defaultValue={params.get('buscar')||''}/></ErpField>
      <ErpField label="Tipo de movimiento"><select name="tipo" defaultValue={params.get('tipo')||''}><option value="">Todos los tipos</option>{tipos.map(t=><option key={t} value={t}>{etiqueta(t)}</option>)}</select></ErpField>
      <ErpField label="Proyecto del movimiento"><select name="proyecto_id" defaultValue={params.get('proyecto_id')||''} disabled={!catalogos.loaded||!!catalogos.error}><option value="">Todos los proyectos</option>{params.has('proyecto_id')&&!catalogos.proyectos.some(p=>String(p.id)===params.get('proyecto_id'))&&<option value={params.get('proyecto_id')!}>Proyecto filtrado #{params.get('proyecto_id')}</option>}{catalogos.proyectos.map(p=><option value={p.id} key={p.id}>{p.nombre}{p.estado==='ACTIVO'?'':' (inactivo)'}</option>)}</select></ErpField>
      <ErpField label="Proveedor del movimiento"><select name="proveedor_id" defaultValue={params.get('proveedor_id')||''} disabled={!catalogos.loaded||!!catalogos.error}><option value="">Todos los proveedores</option>{params.has('proveedor_id')&&!catalogos.proveedores.some(p=>String(p.id)===params.get('proveedor_id'))&&<option value={params.get('proveedor_id')!}>Proveedor filtrado #{params.get('proveedor_id')}</option>}{catalogos.proveedores.map(p=><option value={p.id} key={p.id}>{p.razon_social}{p.estado==='ACTIVO'?'':' (inactivo)'}</option>)}</select></ErpField>
      <ErpField label="Desde"><input name="fecha_desde" type="date" defaultValue={params.get('fecha_desde')||''}/></ErpField>
      <ErpField label="Hasta"><input name="fecha_hasta" type="date" defaultValue={params.get('fecha_hasta')||''}/></ErpField>
      <ErpFormActions><button className="erp-button erp-button-primary" type="submit" disabled={guardando}>Aplicar filtros</button><button className="erp-button" type="button" disabled={guardando} onClick={()=>{setParams({});setError('');setVersion(v=>v+1);}}>Limpiar filtros</button></ErpFormActions>
    </form>
    {catalogos.error&&<ErpState kind="error" title="Filtros no disponibles" description={catalogos.error} onRetry={()=>setCatalogoVersion(v=>v+1)}/>}
    {Number.isSafeInteger(detalleId)&&detalleId!==0&&<DetalleMovimientoPanel id={detalleId} version={version} onClose={()=>{const values=new URLSearchParams(params);values.delete('detalle');setParams(values);}}/>}
    {error&&!pendiente&&<ErpState kind="error" title="Revisa la operación" description={error}/>}{aviso&&<p role="status" className="movimientos-aviso">{aviso}</p>}
    {cargando?<ErpState kind="loading" title="Cargando movimientos…"/>:listado.error?<ErpState kind="error" title="No se pudo cargar el historial" description={listado.error} onRetry={()=>setVersion(v=>v+1)}/>:datos&&<>
      <div className="erp-surface"><ErpPageHeader level={2} title="Historial de movimientos" description={`${datos.total.toLocaleString('es-PE')} detalles encontrados. Cantidades y costos según el registro del servidor.`}/>
        <div id="movimientos-resultados" className="erp-mobile-only"><ErpPagination page={datos.pagina} pages={Math.max(1,Math.ceil(datos.total/datos.limite))} total={datos.total} disabled={cargando||guardando} onChange={irPagina}/></div>
        <ErpDataTable rows={datos.items} rowKey={item => item.detalle_id} caption="Movimientos y detalles de productos" paginado={false} mobileActionKey="c11" mobileSummary={item=><>
          <strong>{item.codigo} · {item.descripcion}</strong><span>{item.fecha} · #{item.id} · {etiqueta(item.tipo)}</span>
          <span>{item.almacen_codigo} · {numero(item.cantidad)} {item.unidad} · Costo total S/ {costo(item.costo_total)}</span>
          <span>{documento(item)}</span><ErpStatusBadge tone={item.estado==='CONFIRMADO'?'success':'neutral'}>{etiqueta(item.estado)}</ErpStatusBadge>
        </>} emptyState={<ErpState kind="empty" title="Sin movimientos" description="No hay resultados para los filtros y accesos de tu sesión." />} columns={[
          { key: 'c0', label: 'Fecha / movimiento', render: item => <>{item.fecha}<small>#{item.id} · {item.origen}</small></> },
          { key: 'c1', label: 'Tipo / estado', render: item => <><span className="movimientos-tipo">{etiqueta(item.tipo)}</span><ErpStatusBadge tone={item.estado==='CONFIRMADO'?'success':'neutral'}>{etiqueta(item.estado)}</ErpStatusBadge></> },
          { key: 'c2', label: 'Almacén', render: item => <><strong>{item.almacen_codigo}</strong><small>{item.almacen_nombre}</small></> },
          { key: 'c3', label: 'Documento / motivo', render: item => <>{documento(item)}<small>{item.motivo||'Sin motivo registrado'}</small></> },
          { key: 'c4', label: 'Proyecto / proveedor', render: item => <>{item.proyecto||item.proveedor||'—'}</> },
          { key: 'c5', label: 'Usuario', render: item => <>{item.usuario_nombre||item.usuario||'Sin usuario registrado'}<small>{item.usuario_rol||'Histórico'}</small></> },
          { key: 'c6', label: 'Producto', render: item => <><strong>{item.codigo}</strong><span>{item.descripcion}</span><small>{item.marca||'Sin marca'}</small></> },
          { key: 'c7', label: 'Unidad', render: item => <>{item.unidad}</> },
          { key: 'c8', label: 'Cantidad', className: 'n', render: item => <>{numero(item.cantidad)}</> },
          { key: 'c9', label: 'Costo unitario', className: 'n', render: item => <>{costo(item.costo_unitario)}<small>{item.metodo_valorizacion||'—'}</small></> },
          { key: 'c10', label: 'Costo total', className: 'n', render: item => <>{costo(item.costo_total)}</> },
          { key: 'c11', label: 'Acciones', render: item => <><button type="button" className="erp-button" aria-label={`Ver movimiento #${item.id}`} onClick={()=>{const values=new URLSearchParams(params);values.set('detalle',String(item.id));setParams(values);}}><span className="erp-desktop-only">Ver movimiento #{item.id}</span><span className="erp-mobile-only">Ver detalle</span></button>{item.estado==='CONFIRMADO'&&<button type="button" className="erp-button erp-button-danger" aria-label={`Anular movimiento #${item.id}`} disabled={guardando} onClick={()=>{setPendiente(item);setMotivo('');setError('');}}><span className="erp-desktop-only">Anular movimiento #{item.id}</span><span className="erp-mobile-only">Anular</span></button>}</> }        ]} />
        <ErpPagination page={datos.pagina} pages={Math.max(1,Math.ceil(datos.total/datos.limite))} total={datos.total} disabled={cargando||guardando} onChange={irPagina}/>
      </div>
    </>}
    <ErpConfirmationDialog trapFocus open={!!pendiente} title={pendiente?`Anular movimiento #${pendiente.id}`:'Anular movimiento'} confirmLabel="Confirmar anulación" destructive busy={guardando} onCancel={()=>{if(!guardando){setPendiente(null);setError('');}}} onConfirm={()=>void anular()}>
      {pendiente&&<><p>Revisa el movimiento completo: la anulación afecta a <strong>todos sus detalles</strong>, aunque el listado muestre una fila por producto.</p><dl className="movimientos-revision"><dt>Fecha / tipo</dt><dd>{pendiente.fecha} · {etiqueta(pendiente.tipo)}</dd><dt>Almacén</dt><dd>{pendiente.almacen_nombre}</dd><dt>Documento</dt><dd>{documento(pendiente)}</dd><dt>Proyecto / proveedor</dt><dd>{pendiente.proyecto||pendiente.proveedor||'—'}</dd><dt>Detalle seleccionado</dt><dd>{pendiente.codigo} · {pendiente.descripcion} · {numero(pendiente.cantidad)} {pendiente.unidad}</dd></dl><p>El servidor comprobará el estado, los consumos FIFO y las restricciones antes de aplicar la reversión.</p></>}
      <form ref={form} onSubmit={e=>{e.preventDefault();void anular();}}><ErpField label="Motivo de anulación" required><textarea required maxLength={2000} rows={3} value={motivo} onChange={e=>setMotivo(e.target.value)} disabled={guardando}/></ErpField></form>
      {error&&<ErpState kind="error" title="No se pudo anular el movimiento" description={error}/>}
    </ErpConfirmationDialog>
  </section>;
}
