import { useEffect, useId, useRef, useState } from 'react';
import { mensajeApi } from '../api/client';
import { archivoEvidenciaMaar, listarEvidenciasMaar, subirEvidenciaMaar } from '../api/evidenciasMaar';
import type { EvidenciaMaar } from '../api/evidenciasMaar';
import type { Maar, SeguimientoMaar } from '../api/maar';
import { ErpDataTable } from './erp/ErpDataTable';
import { ErpField, ErpFormActions, ErpFormSection } from './erp/ErpForm';
import { ErpPageHeader, ErpState } from './erp/ErpFeedback';
import { ErpPrivateFilePreview } from './erp/ErpPrivateFilePreview';
import { useErpConfirmation } from './erp/useErpConfirmation';

const tipos:Record<string,string>={APERTURA:'Apertura',SEGUIMIENTO:'Seguimiento',CIERRE:'Cierre'};
const tamano=(bytes:number)=>bytes>=1024*1024?`${(bytes/1024/1024).toLocaleString('es-PE',{maximumFractionDigits:2})} MB`:`${(bytes/1024).toLocaleString('es-PE',{maximumFractionDigits:1})} KB`;
interface Props {maar:Maar;seguimientos:SeguimientoMaar[];disabled:boolean;onBusy:(value:boolean)=>void;onUploaded:()=>void}

export function EvidenciasMaarPanel({maar,seguimientos,disabled,onBusy,onUploaded}:Props){
  const [items,setItems]=useState<EvidenciaMaar[]>([]);
  const [version,setVersion]=useState(0);
  const [cargando,setCargando]=useState(true);
  const [errorListado,setErrorListado]=useState('');
  const [error,setError]=useState('');
  const [aviso,setAviso]=useState('');
  const [tipo,setTipo]=useState('APERTURA');
  const [seguimiento,setSeguimiento]=useState('');
  const [archivo,setArchivo]=useState<File|null>(null);
  const [ocupado,setOcupado]=useState(false);
  const [cargandoArchivo,setCargandoArchivo]=useState(false);
  const [progreso,setProgreso]=useState<number|null>(null);
  const [preview,setPreview]=useState<{url:string;name:string;mime:string}|null>(null);
  const inputRef=useRef<HTMLInputElement>(null);
  const errorRef=useRef<HTMLDivElement>(null);
  const lock=useRef(false);
  const mounted=useRef(true);
  const progressId=useId();
  const {request,dialog}=useErpConfirmation();
  const terminalAnulado=maar.estado==='ANULADO';
  const tipoActual=maar.estado==='CERRADO'?'CIERRE':tipo;
  const opcionesSeguimiento=seguimientos.filter(item=>tipoActual==='CIERRE'?item.tipo==='CIERRE':item.tipo!=='CIERRE');
  const seguimientoActual=tipoActual==='APERTURA'?'':opcionesSeguimiento.some(item=>String(item.id)===seguimiento)?seguimiento:tipoActual==='CIERRE'&&opcionesSeguimiento.length===1?String(opcionesSeguimiento[0].id):'';
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
  useEffect(()=>{
    let vigente=true;
    void listarEvidenciasMaar(maar.id).then(data=>{if(vigente)setItems(data.evidencias);}).catch(e=>{if(vigente)setErrorListado(mensajeApi(e));}).finally(()=>{if(vigente)setCargando(false);});
    return()=>{vigente=false;};
  },[maar.id,version]);
  useEffect(()=>{if(error)errorRef.current?.focus();},[error]);
  useEffect(()=>()=>{if(preview)URL.revokeObjectURL(preview.url);},[preview]);
  function busy(value:boolean){setOcupado(value);onBusy(value);}
  function actualizar(){setErrorListado('');setCargando(true);setVersion(value=>value+1);}
  async function enviar(){
    if(lock.current||disabled||terminalAnulado)return;
    setError('');setAviso('');
    if(!archivo){setError('Selecciona un archivo PDF, JPG, JPEG o PNG.');return;}
    if(!archivo.size||archivo.size>20*1024*1024){setError('El archivo debe tener contenido y no superar 20 MB.');return;}
    if(tipoActual!=='APERTURA'&&!seguimientoActual){setError('Selecciona el seguimiento correspondiente a la evidencia.');return;}
    lock.current=true;
    const acepta=await request({title:'Adjuntar evidencia privada',confirmLabel:'Cargar evidencia',body:<><p>{maar.codigo} · {tipos[tipoActual]}.</p><p>{archivo.name} · {tamano(archivo.size)}.</p>{seguimientoActual&&<p>Seguimiento: {opcionesSeguimiento.find(item=>String(item.id)===seguimientoActual)?.fecha} · {opcionesSeguimiento.find(item=>String(item.id)===seguimientoActual)?.tipo}.</p>}<p>El servidor validará el formato y lo guardará en el expediente autorizado.</p></>});
    if(!acepta){lock.current=false;return;}
    busy(true);setProgreso(null);
    try{
      await subirEvidenciaMaar(maar.id,tipoActual,seguimientoActual ? Number(seguimientoActual) : null,archivo,setProgreso);
      if(!mounted.current)return;
      setArchivo(null);if(inputRef.current)inputRef.current.value='';setAviso('Evidencia registrada correctamente.');actualizar();onUploaded();
    }catch(e){if(mounted.current)setError(mensajeApi(e,'No se confirmó la carga. Actualiza el listado y revisa el archivo antes de reintentar.'));}
    finally{lock.current=false;if(mounted.current){busy(false);setProgreso(null);}}
  }
  async function abrir(item:EvidenciaMaar,download:boolean){
    if(lock.current||disabled)return;
    lock.current=true;busy(true);setCargandoArchivo(true);setError('');
    try{
      const blob=await archivoEvidenciaMaar(maar.id,item.id,download);
      if(!mounted.current)return;
      const url=URL.createObjectURL(blob);
      if(download){const link=document.createElement('a');link.href=url;link.download=item.nombre_original.replace(/[\\/:*?"<>|]/g,'_');link.click();window.setTimeout(()=>URL.revokeObjectURL(url),60000);}
      else setPreview({url,name:item.nombre_original,mime:blob.type.split(';')[0]||item.mime_type});
    }catch(e){if(mounted.current)setError(mensajeApi(e,'No se pudo abrir la evidencia. Actualiza el listado y vuelve a intentarlo.'));}
    finally{lock.current=false;if(mounted.current){setCargandoArchivo(false);busy(false);}}
  }
  return <section className="maar-evidencias">{dialog}<ErpPrivateFilePreview file={preview} onClose={()=>setPreview(null)}/>
    <ErpPageHeader level={2} title="Evidencias privadas" description="Archivos del hallazgo, sus seguimientos y cierre." actions={<button type="button" className="erp-button" disabled={disabled||ocupado||cargando} onClick={actualizar}>Actualizar evidencias</button>}/>
    {error&&<div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="Revisa la evidencia" description={error}/></div>}{errorListado&&<ErpState kind="error" title="No se pudieron cargar evidencias" description={errorListado} onRetry={actualizar}/>}{aviso&&<p className="hse-status" role="status">{aviso}</p>}
    {cargandoArchivo&&<ErpState kind="loading" title="Obteniendo archivo con tu sesión…"/>}
    {cargando&&items.length===0?<ErpState kind="loading" title="Cargando evidencias…"/>:!errorListado&&<ErpDataTable rows={items} rowKey={item=>item.id} caption="Archivos privados del MAAR" searchText={item=>`${item.nombre_original} ${item.tipo_evidencia} ${item.seguimiento_tipo||''}`} columns={[
      {key:'nombre',label:'Archivo',render:item=>item.nombre_original},{key:'tipo',label:'Tipo',render:item=>tipos[item.tipo_evidencia]||item.tipo_evidencia},
      {key:'seguimiento',label:'Seguimiento',render:item=>item.seguimiento_tipo||'Sin seguimiento'}, {key:'tamano',label:'Tamaño',render:item=>tamano(item.tamano_bytes)},
      {key:'fecha',label:'Subido por / fecha',render:item=><>{item.usuario_subida||'Usuario autorizado'}<small className="hse-muted">{new Date(item.creado_en).toLocaleString('es-PE')}</small></>},
      {key:'acciones',label:'Acciones',render:item=><div className="maar-row-actions"><button type="button" className="erp-button" disabled={disabled||ocupado} onClick={()=>void abrir(item,false)}>Ver evidencia</button><button type="button" className="erp-button" disabled={disabled||ocupado} onClick={()=>void abrir(item,true)}>Descargar evidencia</button></div>},
    ]}/>}
    {terminalAnulado?<p role="status">El MAAR está anulado. Se conserva la consulta de sus evidencias; no se admiten nuevas cargas.</p>:<form className="maar-evidencia-form" onSubmit={event=>{event.preventDefault();void enviar();}}><fieldset disabled={disabled||ocupado}><legend>Adjuntar evidencia a {maar.codigo}</legend><ErpFormSection title="Archivo y contexto" description="PDF, JPG, JPEG o PNG, máximo 20 MB. El formato real se verifica en el servidor."><div className="hse-grid">
      <ErpField label="Tipo de evidencia" required><select value={tipoActual} onChange={event=>{setTipo(event.target.value);setSeguimiento('');}}>{(maar.estado==='CERRADO'?['CIERRE']:['APERTURA','SEGUIMIENTO']).map(value=><option key={value} value={value}>{tipos[value]}</option>)}</select></ErpField>
      {tipoActual!=='APERTURA'&&<ErpField label="Seguimiento de la evidencia" required><select value={seguimientoActual} onChange={event=>setSeguimiento(event.target.value)}><option value="">Seleccionar seguimiento</option>{opcionesSeguimiento.map(item=><option key={item.id} value={item.id}>{item.fecha} · {item.tipo} · {item.comentario.slice(0,80)}</option>)}</select></ErpField>}
      <ErpField label="Archivo de evidencia" required><input ref={inputRef} type="file" accept=".pdf,.jpg,.jpeg,.png" onChange={event=>{setArchivo(event.target.files?.[0]??null);setError('');}}/></ErpField>
    </div>{archivo&&<p>{archivo.name} · {tamano(archivo.size)}</p>}
      {ocupado&&!cargandoArchivo&&<div><label htmlFor={progressId}>Progreso de carga</label><progress id={progressId} max={100} value={progreso??undefined}/><p role="status">{progreso===100?'Validando archivo en el servidor…':progreso===null?'Enviando archivo…':`Enviando archivo: ${progreso}%`}</p></div>}
    </ErpFormSection><ErpFormActions><button type="submit" className="erp-button erp-button-primary" disabled={disabled||ocupado||!archivo}>{ocupado?'Cargando…':'Revisar evidencia'}</button><button type="button" className="erp-button" disabled={disabled||ocupado||!archivo} onClick={()=>{setArchivo(null);if(inputRef.current)inputRef.current.value='';}}>Limpiar archivo</button></ErpFormActions></fieldset></form>}
  </section>;
}
