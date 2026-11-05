import { useEffect, useRef, useState } from 'react';
import { mensajeApi } from '../api/client';
import { listarTrabajadoresHse } from '../api/personalHse';
import type { TrabajadorHse } from '../api/personalHse';
import { listarProyectos } from '../api/proyectos';
import type { Proyecto } from '../types/proyecto';
import { consultarDotacionEpp, consultarHistorialEpp, registrarEntregaEpp } from '../api/eppHse';
import type { DotacionEpp, EntregaEppPendiente, EntregaEppResultado, HistorialEpp, MotivoEpp, VarianteEpp } from '../api/eppHse';
import { describirVidaUtilEpp } from '../utils/vidaUtilEpp';
import { esUnidadEntera, formatearCantidad } from '../utils/cantidades';
import { ErpDataTable } from './erp/ErpDataTable';
import { ErpField, ErpFormActions, ErpFormSection } from './erp/ErpForm';
import { ErpPageHeader, ErpState, ErpStatusBadge } from './erp/ErpFeedback';
import { useErpConfirmation } from './erp/useErpConfirmation';

interface Linea { producto:VarianteEpp; tipo:string; cantidad:string; motivo:MotivoEpp|''; justificacion:string }
const motivos:Record<MotivoEpp,string>={DOTACION_INICIAL:'Dotación inicial',REPOSICION_PROGRAMADA:'Reposición programada',REPOSICION_ANTICIPADA:'Reposición anticipada',CAMBIO_TALLA:'Cambio de talla',PERDIDA:'Pérdida',DETERIORO:'Deterioro',OTRO:'Otro'};
const estados:Record<string,string>={SIN_ENTREGA:'Sin entrega',TIPO_INACTIVO:'Tipo inactivo',VENCIDO:'Vencido',VENCE_HOY:'Vence hoy',INCOMPLETO:'Incompleto',SIN_VIDA_UTIL:'Sin vida útil',POR_VENCER:'Por vencer',VIGENTE:'Vigente'};
const fechaLocal=()=>new Date(Date.now()-new Date().getTimezoneOffset()*60000).toISOString().slice(0,10);
const costo=(valor:number|string)=>new Intl.NumberFormat('es-PE',{minimumFractionDigits:2,maximumFractionDigits:6}).format(Number(valor));
interface Props {onBusy:(value:boolean)=>void;onDirty:(value:boolean)=>void}

export function EppDotacion({onBusy,onDirty}:Props) {
  const [trabajadores,setTrabajadores]=useState<TrabajadorHse[]>([]);
  const [proyectos,setProyectos]=useState<Proyecto[]>([]);
  const [trabajador,setTrabajador]=useState('');
  const [tipoSeleccionado,setTipoSeleccionado]=useState<number|null>(null);
  const [dotacion,setDotacion]=useState<DotacionEpp|null>(null);
  const [historial,setHistorial]=useState<HistorialEpp|null>(null);
  const [lineas,setLineas]=useState<Linea[]>([]);
  const [fecha,setFecha]=useState(fechaLocal);
  const [proyecto,setProyecto]=useState('');
  const [documento,setDocumento]=useState('');
  const [observacion,setObservacion]=useState('');
  const [cargando,setCargando]=useState(true);
  const [consultando,setConsultando]=useState(false);
  const [version,setVersion]=useState(0);
  const [catalogoVersion,setCatalogoVersion]=useState(0);
  const [ocupado,setOcupado]=useState(false);
  const [error,setError]=useState('');
  const [errorCatalogos,setErrorCatalogos]=useState('');
  const [errorProyectos,setErrorProyectos]=useState('');
  const [errorDotacion,setErrorDotacion]=useState('');
  const [errorHistorial,setErrorHistorial]=useState('');
  const [resultado,setResultado]=useState<EntregaEppResultado|EntregaEppPendiente|null>(null);
  const errorRef=useRef<HTMLDivElement>(null);
  const lock=useRef(false);
  const {request,dialog}=useErpConfirmation();
  const persona=trabajadores.find(item=>item.id===Number(trabajador));
  const tipoVisible=dotacion?.items.find(item=>item.tipo_epp_id===tipoSeleccionado)??dotacion?.items[0];
  useEffect(()=>{
    let vigente=true;
    Promise.allSettled([listarTrabajadoresHse(),listarProyectos({soloActivos:true})]).then(([personal,obras])=>{
      if(!vigente)return;
      if(personal.status==='fulfilled')setTrabajadores(personal.value);else setErrorCatalogos(mensajeApi(personal.reason));
      if(obras.status==='fulfilled')setProyectos(obras.value);else setErrorProyectos(mensajeApi(obras.reason));
      setCargando(false);
    });return()=>{vigente=false;};
  },[catalogoVersion]);
  useEffect(()=>{
    if(!trabajador)return;
    let vigente=true;
    Promise.allSettled([consultarDotacionEpp(Number(trabajador)),consultarHistorialEpp(Number(trabajador))]).then(([dot,his])=>{
      if(!vigente)return;
      if(dot.status==='fulfilled')setDotacion(dot.value);else setErrorDotacion(mensajeApi(dot.reason));
      if(his.status==='fulfilled')setHistorial(his.value);else setErrorHistorial(mensajeApi(his.reason));
      setConsultando(false);
    });return()=>{vigente=false;};
  },[trabajador,version]);
  useEffect(()=>{if(error)errorRef.current?.focus();},[error]);
  function refrescar(){setDotacion(null);setHistorial(null);setErrorDotacion('');setErrorHistorial('');setConsultando(true);setVersion(v=>v+1);}
  async function cambiarTrabajador(valor:string){
    if(lock.current||valor===trabajador)return;
    lock.current=true;
    const acepta=!lineas.length||await request({title:'Cambiar trabajador',confirmLabel:'Cambiar y quitar selección',body:<p>Se quitarán {lineas.length} productos seleccionados para {persona?.nombre_completo}. La entrega todavía no se ha registrado.</p>});
    lock.current=false;if(!acepta)return;
    setTrabajador(valor);setTipoSeleccionado(null);setLineas([]);onDirty(false);setResultado(null);setError('');setDotacion(null);setHistorial(null);setErrorDotacion('');setErrorHistorial('');setConsultando(Boolean(valor));
  }
  function agregar(producto:VarianteEpp,tipo:string){
    if(lock.current)return;
    setLineas(actual=>actual.some(item=>item.producto.producto_epp_id===producto.producto_epp_id)?actual:[...actual,{producto,tipo,cantidad:'1',motivo:'',justificacion:''}]);onDirty(true);setResultado(null);
  }
  function cambiarLinea(id:number,datos:Partial<Linea>){setLineas(actual=>actual.map(item=>item.producto.producto_epp_id===id?{...item,...datos}:item));onDirty(true);}
  async function guardar(){
    if(lock.current||!persona?.activo||!lineas.length)return;
    setError('');
    if(!fecha){setError('Indica la fecha de entrega.');return;}
    const invalida=lineas.find(item=>!item.cantidad.trim()||!Number.isFinite(Number(item.cantidad))||Number(item.cantidad)<=0||(esUnidadEntera(item.producto.unidad)?!Number.isInteger(Number(item.cantidad)):!/^\d+(\.\d{1,2})?$/.test(item.cantidad)));
    if(invalida){setError(`Revisa la cantidad de ${invalida.producto.codigo} según su unidad ${invalida.producto.unidad}.`);return;}
    lock.current=true;
    const acepta=await request({title:'Confirmar entrega EPP',confirmLabel:'Registrar entrega EPP',body:<><p>{persona.nombre_completo} · {persona.documento||'Sin documento'} · {fecha}.</p><p>Proyecto: {proyectos.find(item=>item.id===Number(proyecto))?.nombre||'Sin proyecto'}. Documento: {documento.trim()||'Numeración automática del servidor'}.</p><ul>{lineas.map(item=><li key={item.producto.producto_epp_id}>{item.producto.codigo} · {item.producto.descripcion} · Talla {item.producto.talla||'—'}: {formatearCantidad(item.cantidad)} {item.producto.unidad} · {item.motivo ? motivos[item.motivo] : 'Motivo determinado por el backend'}</li>)}</ul><p>El servidor valida disponibilidad, motivo y vida útil, calcula FIFO y registra la salida de el inventario de EPP. Si hay inventario físico abierto, puede dejar la operación pendiente para su cierre.</p></>});
    if(!acepta){lock.current=false;return;}
    setOcupado(true);onBusy(true);
    try{
      const data=await registrarEntregaEpp({fecha,trabajador_id:persona.id,proyecto_id:proyecto ? Number(proyecto) : null,tipo_documento:'FICHA_EPP',numero_documento:documento.trim()||null,observacion:observacion.trim()||null,detalles:lineas.map(item=>({producto_epp_id:item.producto.producto_epp_id,cantidad:Number(item.cantidad),motivo_entrega:item.motivo||null,justificacion:item.justificacion.trim()||null}))});
      setResultado(data);setLineas([]);setDocumento('');setObservacion('');onDirty(false);refrescar();
    }catch(e){setError(mensajeApi(e,'No se pudo registrar la entrega. La selección permanece disponible.'));}
    finally{lock.current=false;setOcupado(false);onBusy(false);}
  }
  return <section className="epp-dotacion">
    {dialog}<ErpPageHeader level={2} title="Dotación y entregas" description="Consulta la matriz del trabajador, selecciona las variantes y revisa antes de confirmar."/>
    {error&&<div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="No se pudo registrar la entrega" description={error}/></div>}
    {errorCatalogos&&<ErpState kind="error" title="No se pudieron cargar trabajadores" description={errorCatalogos} onRetry={()=>{setErrorCatalogos('');setErrorProyectos('');setCargando(true);setCatalogoVersion(v=>v+1);}}/>}
    {cargando?<ErpState kind="loading" title="Cargando personal y proyectos…"/>:<section className="erp-card"><ErpField label="Trabajador"><select value={trabajador} disabled={ocupado} onChange={event=>void cambiarTrabajador(event.target.value)}><option value="">Seleccionar trabajador</option>{trabajadores.map(item=><option key={item.id} value={item.id}>{item.nombre_completo} · {item.documento||'Sin documento'}{item.activo?'':' (inactivo)'}</option>)}</select></ErpField>{persona&&<p>{persona.cargo||'Sin cargo'} · {persona.area||'Sin área'}{persona.activo?'':' · No se permiten nuevas entregas a este trabajador inactivo.'}</p>}</section>}
    {trabajador&&<>
      {consultando?<ErpState kind="loading" title="Consultando dotación e historial…"/>:<>
        {errorDotacion&&<ErpState kind="error" title="Dotación no disponible" description={errorDotacion} onRetry={refrescar}/>}
        {dotacion&&<section className="erp-card"><ErpPageHeader level={2} title={dotacion.matriz_epp} description={`${dotacion.cargo} · Referencia: ${dotacion.fecha_referencia}`} actions={<button type="button" className="erp-button" disabled={ocupado} onClick={refrescar}>Actualizar dotación</button>}/>
          <p role="status">{dotacion.total_cumplidos} tipos cumplidos · {dotacion.total_pendientes} pendientes · {dotacion.total_por_vencer} por vencer · {dotacion.total_vencidos} vencidos</p>
          <ErpDataTable rows={dotacion.items} rowKey={item=>item.tipo_epp_id} caption="Dotación actual calculada por el servidor" columns={[
            {key:'tipo',label:'Tipo EPP',render:item=><>{item.tipo_epp}<small className="epp-muted">{item.obligatorio?'Obligatorio':'Opcional'} · Requerido: {item.cantidad_requerida}</small></>},
            {key:'estado',label:'Estado',render:item=><ErpStatusBadge tone={item.requiere_atencion?'warning':'success'}>{estados[item.estado]??item.estado}</ErpStatusBadge>},
            {key:'pendiente',label:'Por entregar',render:item=>formatearCantidad(item.cantidad_por_entregar)},
            {key:'ultima',label:'Última entrega',render:item=>item.ultima_entrega_fecha||'Sin entrega'},
            {key:'proxima',label:'Próxima reposición',render:item=>item.proxima_reposicion||'Sin fecha'},
            {key:'vida',label:'Vida útil aplicada en última entrega',render:item=>describirVidaUtilEpp(item.vida_util_valor_ultima_entrega,item.vida_util_unidad_ultima_entrega)},
            {key:'variantes',label:'Inventario',render:item=><button type="button" className="erp-button" disabled={ocupado} aria-pressed={tipoVisible?.tipo_epp_id===item.tipo_epp_id} onClick={()=>setTipoSeleccionado(item.tipo_epp_id)}>Ver variantes</button>},
          ]}/>
          {tipoVisible&&[tipoVisible].map(item=><ErpFormSection key={item.tipo_epp_id} title={`Variantes de ${item.tipo_epp}`} description={item.observacion_matriz||undefined}>
            <ErpDataTable rows={item.variantes} rowKey={variante=>variante.producto_epp_id} caption={`Variantes disponibles: ${item.tipo_epp}`} columns={[
              {key:'producto',label:'Producto',render:variante=><>{variante.codigo} · {variante.descripcion}<small className="epp-muted">{variante.marca||'Sin marca'} · Talla {variante.talla||'—'}</small></>},
              {key:'unidad',label:'Unidad',render:variante=>variante.unidad},{key:'stock',label:'Actual / reservado / disponible',render:variante=>`${formatearCantidad(variante.stock_actual)} / ${formatearCantidad(variante.stock_reservado)} / ${formatearCantidad(variante.stock_disponible)}`},
              {key:'minimo',label:'Stock mínimo',render:variante=><>{formatearCantidad(variante.stock_minimo)}{variante.bajo_stock_minimo&&<ErpStatusBadge tone="warning">Bajo mínimo</ErpStatusBadge>}</>},
              {key:'accion',label:'Selección',render:variante=><button type="button" className="erp-button" disabled={ocupado||!persona?.activo||Number(variante.stock_disponible)<=0||lineas.some(linea=>linea.producto.producto_epp_id===variante.producto_epp_id)} onClick={()=>agregar(variante,item.tipo_epp)} aria-label={`Seleccionar ${variante.codigo}`}>{lineas.some(linea=>linea.producto.producto_epp_id===variante.producto_epp_id)?'Seleccionado':'Seleccionar'}</button>},
            ]}/>
          </ErpFormSection>)}
        </section>}
      </>}
      {lineas.length>0&&<form className="epp-editor" onChange={()=>onDirty(true)} onSubmit={event=>{event.preventDefault();void guardar();}}><fieldset disabled={ocupado}><legend>Entrega EPP a {persona?.nombre_completo}</legend>
        <ErpFormSection title="Datos de entrega"><div className="epp-grid">
          <ErpField label="Fecha de entrega" required><input type="date" value={fecha} onChange={event=>setFecha(event.target.value)}/></ErpField>
          <ErpField label="Proyecto de la entrega" hint="La asignación corresponde a este evento, no al trabajador de forma permanente."><select value={proyecto} disabled={Boolean(errorProyectos)} onChange={event=>setProyecto(event.target.value)}><option value="">Sin proyecto</option>{proyectos.map(item=><option key={item.id} value={item.id}>{item.nombre}</option>)}</select></ErpField>
          <ErpField label="Número de ficha" hint="Opcional. El servidor genera el número cuando se deja vacío."><input maxLength={60} value={documento} onChange={event=>setDocumento(event.target.value)}/></ErpField>
          <ErpField label="Observación de entrega"><textarea maxLength={2000} value={observacion} onChange={event=>setObservacion(event.target.value)}/></ErpField>
        </div>{errorProyectos&&<ErpState kind="error" title="Proyectos no disponibles" description={errorProyectos}/>}</ErpFormSection>
        {lineas.map(item=><ErpFormSection key={item.producto.producto_epp_id} title={`${item.producto.codigo} · ${item.producto.descripcion}`} description={`${item.tipo} · Talla ${item.producto.talla||'—'} · Disponible consultado: ${formatearCantidad(item.producto.stock_disponible)} ${item.producto.unidad}`}><div className="epp-grid">
          <ErpField label={`Cantidad de ${item.producto.codigo}`} required><input type="number" min={esUnidadEntera(item.producto.unidad)?'1':'0.01'} step={esUnidadEntera(item.producto.unidad)?'1':'0.01'} value={item.cantidad} onChange={event=>cambiarLinea(item.producto.producto_epp_id,{cantidad:event.target.value})}/></ErpField>
          <ErpField label={`Motivo de ${item.producto.codigo}`}><select value={item.motivo} onChange={event=>cambiarLinea(item.producto.producto_epp_id,{motivo:event.target.value as MotivoEpp|''})}><option value="">Determinado por el servidor</option>{Object.entries(motivos).map(([valor,texto])=><option key={valor} value={valor}>{texto}</option>)}</select></ErpField>
          <ErpField label={`Justificación de ${item.producto.codigo}`} hint="Una reposición antes del vencimiento requiere motivo explícito y justificación."><textarea maxLength={2000} value={item.justificacion} onChange={event=>cambiarLinea(item.producto.producto_epp_id,{justificacion:event.target.value})}/></ErpField>
        </div><button type="button" className="erp-button" onClick={()=>{const siguientes=lineas.filter(linea=>linea.producto.producto_epp_id!==item.producto.producto_epp_id);setLineas(siguientes);onDirty(siguientes.length>0);}}>Quitar {item.producto.codigo}</button></ErpFormSection>)}
        <ErpFormActions><button type="submit" className="erp-button erp-button-primary" disabled={ocupado||!persona?.activo}>{ocupado?'Registrando…':'Revisar entrega EPP'}</button></ErpFormActions>
      </fieldset></form>}
      {resultado&&('entrega_epp_id' in resultado?<section className="erp-card epp-result"><ErpPageHeader level={2} title="Entrega EPP registrada" description={`${resultado.numero_documento} · ${resultado.trabajador} · ${resultado.fecha}`}/><p role="status">Almacén: {resultado.almacen_codigo}. Costo real del servidor: {costo(resultado.costo_total)}.</p>
        {resultado.detalles.map(item=><ErpFormSection key={item.entrega_epp_detalle_id} title={`${item.codigo} · ${item.descripcion}`} description={`Stock: ${formatearCantidad(item.stock_anterior)} → ${formatearCantidad(item.stock_nuevo)}. Próxima reposición: ${item.proxima_reposicion||'Sin fecha'}.`}>
          <ErpDataTable rows={item.fifo} rowKey={lote=>lote.lote_id} caption={`FIFO aplicado: ${item.codigo}`} columns={[
            {key:'lote',label:'Lote',render:lote=>lote.lote_id},{key:'fecha',label:'Entrada',render:lote=>lote.fecha_entrada},
            {key:'cantidad',label:'Cantidad consumida',render:lote=>formatearCantidad(lote.cantidad_consumida)}, {key:'costo',label:'Costo unitario real',render:lote=>costo(lote.costo_unitario_real)},{key:'total',label:'Costo total real',render:lote=>costo(lote.costo_total_real)},
          ]}/>
        </ErpFormSection>)}
      </section>:<p role="status" className="epp-status">{resultado.mensaje} · Inventario {resultado.inventario_codigo} · Operación #{resultado.id}. La entrega permanece pendiente; verifica su procesamiento desde inventarios.</p>)}
      {errorHistorial&&<ErpState kind="error" title="Historial no disponible" description={errorHistorial} onRetry={refrescar}/>}
      {historial&&!consultando&&<section className="erp-card"><ErpPageHeader level={2} title="Historial de entregas EPP" description={`${historial.total_entregas} entregas · ${historial.total_detalles} productos · Costo acumulado del servidor: ${costo(historial.gasto_total)}`}/>
        <ErpDataTable rows={historial.historial} rowKey={item=>item.entrega_epp_detalle_id} caption="Entregas autorizadas del trabajador" searchText={item=>`${item.codigo} ${item.descripcion} ${item.numero_documento||''} ${item.motivo_entrega}`} columns={[
          {key:'fecha',label:'Fecha / ficha',render:item=><>{item.fecha}<small className="epp-muted">{item.numero_documento||'Sin número'}</small></>}, {key:'producto',label:'Producto',render:item=>`${item.codigo} · ${item.descripcion}`},
          {key:'cantidad',label:'Cantidad',render:item=>formatearCantidad(item.cantidad)},{key:'motivo',label:'Motivo',render:item=><>{motivos[item.motivo_entrega as MotivoEpp]||item.motivo_entrega}<small className="epp-muted">{item.justificacion}</small></>},
          {key:'vida',label:'Vida útil registrada',render:item=>describirVidaUtilEpp(item.vida_util_valor_aplicada,item.vida_util_unidad_aplicada)},
          {key:'reposicion',label:'Próxima reposición',render:item=>item.proxima_reposicion||'Sin fecha'},{key:'costo',label:'Costo total',render:item=>costo(item.costo_total)},
        ]}/>
      </section>}
    </>}
    {!trabajador&&!cargando&&<ErpState kind="empty" title="Selecciona un trabajador" description="La dotación y el historial se consultan según sus permisos y proyectos autorizados."/>}
  </section>;
}
