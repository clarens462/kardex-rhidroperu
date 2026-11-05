import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { listarDocumentosCompra, obtenerArchivoDocumentoCompra, subirDocumentoCompra } from '../api/documentosCompra';
import { mensajeApi } from '../api/client';
import type { DocumentoCompraItem } from '../types/documentoCompra';
import { ErpDataTable } from './erp/ErpDataTable';
import { ErpField, ErpFormActions, ErpFormSection } from './erp/ErpForm';
import { ErpPageHeader, ErpState, ErpStatusBadge } from './erp/ErpFeedback';
import { ErpPrivateFilePreview } from './erp/ErpPrivateFilePreview';
import { useErpConfirmation } from './erp/useErpConfirmation';
import './CompraDocumentosPanel.css';

interface Props {compra:{movimiento_id:number;estado_documental:string;tipo_documento:string|null;numero_documento:string|null};onCambio?:()=>void|Promise<void>;onBusy?:(busy:boolean)=>void;disabled?:boolean}
const tipos:Record<string,string>={FACTURA:'Factura',BOLETA:'Boleta',GUIA_REMISION:'Guía de remisión',ORDEN_COMPRA:'Orden de compra',COTIZACION:'Cotización',NOTA_CREDITO:'Nota de crédito',NOTA_DEBITO:'Nota de débito',COMPROBANTE_PAGO:'Comprobante de pago',OTRO:'Otro'};
const tamano=(bytes:number)=>`${(bytes/1024).toLocaleString('es-PE',{maximumFractionDigits:1})} KB`;
export function CompraDocumentosPanel(props:Props){return <DocumentosExpediente key={props.compra.movimiento_id} {...props}/>;}

function DocumentosExpediente({compra,onCambio,onBusy,disabled=false}:Props){
  const [listado,setListado]=useState<{version:number;items:DocumentoCompraItem[];estado:string;error:string}|null>(null);
  const [version,setVersion]=useState(0);
  const [tipo,setTipo]=useState(()=>tipos[compra.tipo_documento||''] ? compra.tipo_documento! : 'FACTURA');
  const [numero,setNumero]=useState(compra.numero_documento||'');
  const [observacion,setObservacion]=useState('');
  const [archivo,setArchivo]=useState<File|null>(null);
  const [busy,setBusy]=useState(false),[progreso,setProgreso]=useState<number|null>(null);
  const [error,setError]=useState(''),[aviso,setAviso]=useState('');
  const [preview,setPreview]=useState<{url:string;name:string;mime:string}|null>(null);
  const lock=useRef(false),mounted=useRef(true),input=useRef<HTMLInputElement>(null),errorRef=useRef<HTMLDivElement>(null);
  const {request,dialog}=useErpConfirmation();
  const cargando=listado?.version!==version;
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
  useEffect(()=>{if(error)errorRef.current?.focus();},[error]);
  useEffect(()=>()=>{if(preview)URL.revokeObjectURL(preview.url);},[preview]);
  useEffect(()=>{
    let activo=true;
    void listarDocumentosCompra(compra.movimiento_id).then(data=>{if(activo)setListado({version,items:data.documentos,estado:data.estado_documental,error:''});}).catch(e=>{if(activo)setListado({version,items:[],estado:compra.estado_documental,error:mensajeApi(e)});});
    return()=>{activo=false;};
  },[compra.movimiento_id,compra.estado_documental,version]);
  function ocupado(value:boolean){setBusy(value);onBusy?.(value);}
  async function subir(event:FormEvent<HTMLFormElement>){
    event.preventDefault();if(lock.current||disabled)return;setError('');setAviso('');
    if(!archivo||!archivo.size||archivo.size>20*1024*1024){setError('Selecciona un PDF, JPG, JPEG o PNG con contenido y de hasta 20 MB.');return;}
    const numeroActual=compra.numero_documento||numero.trim();
    if(!numeroActual){setError('Indica el número del comprobante.');return;}
    lock.current=true;
    const acepta=await request({title:'Adjuntar documento de compra',confirmLabel:'Cargar documento',body:<><p>Movimiento #{compra.movimiento_id} · {tipos[tipo]} · {numeroActual}</p><p>{archivo.name} · {tamano(archivo.size)}</p><p>Se guardará una nueva versión privada de este tipo de documento. El servidor determinará su estado documental y conservará las versiones anteriores.</p></>});
    if(!acepta){lock.current=false;return;}
    ocupado(true);setProgreso(null);
    try{
      const resultado=await subirDocumentoCompra({movimiento_id:compra.movimiento_id,tipo_documento:tipo,numero_documento:numeroActual,observacion:observacion.trim()||null,archivo},setProgreso);
      if(!mounted.current)return;
      setListado(previous=>previous ? {...previous,estado:resultado.estado_documental} : previous);setAviso(`Documento registrado: versión ${resultado.version}.`);setArchivo(null);setObservacion('');if(input.current)input.current.value='';setVersion(v=>v+1);
      try{await onCambio?.();}catch{if(mounted.current)setAviso(`Documento registrado: versión ${resultado.version}. No se pudo actualizar la vista general; actualízala antes de continuar.`);}
    }catch(e){if(mounted.current)setError(mensajeApi(e,'No se confirmó la carga. Actualiza los documentos antes de reintentar.'));}
    finally{lock.current=false;if(mounted.current){ocupado(false);setProgreso(null);}}
  }
  async function abrir(item:DocumentoCompraItem,descargar:boolean){
    if(lock.current||disabled)return;lock.current=true;ocupado(true);setError('');
    try{const blob=await obtenerArchivoDocumentoCompra(item.id,descargar);if(!mounted.current)return;const url=URL.createObjectURL(blob);
      if(descargar){const link=document.createElement('a');link.href=url;link.download=item.nombre_original.replace(/[\\/:*?"<>|]/g,'_');link.click();window.setTimeout(()=>URL.revokeObjectURL(url),60000);}
      else setPreview({url,name:item.nombre_original,mime:blob.type.split(';')[0]||item.mime_type});
    }catch(e){if(mounted.current)setError(mensajeApi(e,'No se pudo obtener el archivo privado.'));}
    finally{lock.current=false;if(mounted.current)ocupado(false);}
  }
  return <section className="compra-doc-panel erp-card" aria-label={`Documentos de compra #${compra.movimiento_id}`}>
    {dialog}<ErpPrivateFilePreview file={preview} onClose={()=>setPreview(null)}/>
    <ErpPageHeader level={2} title={`Documentos de compra #${compra.movimiento_id}`} description="Expediente privado y versiones de documentos." actions={<button type="button" className="erp-button" disabled={busy||cargando||disabled} onClick={()=>setVersion(v=>v+1)}>Actualizar documentos</button>}/>
    <p>Estado documental: <ErpStatusBadge tone={(listado?.estado||compra.estado_documental)==='VERIFICADA'?'success':'neutral'}>{listado?.estado||compra.estado_documental}</ErpStatusBadge></p>
    {error&&<div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="Revisa el documento" description={error}/></div>}{aviso&&<p role="status">{aviso}</p>}
    <form className="compra-doc-form" onSubmit={subir}><ErpFormSection title="Adjuntar nueva versión" description="PDF, JPG, JPEG o PNG. Máximo 20 MB. La revisión contable se realiza por separado."><fieldset disabled={busy||disabled}>
      <ErpField label="Tipo de documento" required><select value={tipo} onChange={e=>setTipo(e.target.value)}>{Object.entries(tipos).map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></ErpField>
      <ErpField label="Número del comprobante" required hint={compra.numero_documento?'Número registrado en la compra.':undefined}><input required maxLength={60} value={compra.numero_documento||numero} onChange={e=>setNumero(e.target.value)} readOnly={!!compra.numero_documento}/></ErpField>
      <ErpField label="Archivo de compra" required><input ref={input} required type="file" accept=".pdf,.jpg,.jpeg,.png" onChange={e=>{setArchivo(e.target.files?.[0]||null);setError('');}}/></ErpField>
      <ErpField label="Observación del archivo"><textarea rows={2} value={observacion} onChange={e=>setObservacion(e.target.value)}/></ErpField>
    </fieldset></ErpFormSection>
      {archivo&&<p>{archivo.name} · {tamano(archivo.size)}</p>}{busy&&<p role="status">Procesando archivo privado…</p>}{busy&&progreso!==null&&<progress aria-label="Progreso de carga del documento" max={100} value={progreso}/>}
      <ErpFormActions><button type="submit" className="erp-button erp-button-primary" disabled={busy||disabled}>Revisar documento</button></ErpFormActions>
    </form>
    {cargando?<ErpState kind="loading" title="Cargando documentos…"/>:listado?.error?<ErpState kind="error" title="No se pudo cargar el expediente" description={listado.error} onRetry={()=>setVersion(v=>v+1)}/>:<ErpDataTable rows={listado?.items||[]} rowKey={item=>item.id} caption="Versiones privadas de documentos de compra" columns={[
      {key:'archivo',label:'Documento',render:item=><><strong>{tipos[item.tipo_documento]||item.tipo_documento}</strong><span>{item.nombre_original}</span><small>{tamano(item.tamano_bytes)}</small></>},
      {key:'version',label:'Versión',render:item=><>v{item.version} · <ErpStatusBadge tone={item.activo?'success':'neutral'}>{item.activo?'Actual':'Histórica'}</ErpStatusBadge></>},
      {key:'fecha',label:'Registro',render:item=><>{new Date(item.fecha_subida).toLocaleString('es-PE')}<small>{item.usuario_subida||'Sin usuario disponible'}</small></>},
      {key:'observacion',label:'Observación',render:item=>item.observacion||'—'},
      {key:'acciones',label:'Archivo privado',render:item=><div className="compra-doc-acciones"><button type="button" className="erp-button" disabled={busy||disabled} onClick={()=>void abrir(item,false)}>Ver archivo</button><button type="button" className="erp-button" disabled={busy||disabled} onClick={()=>void abrir(item,true)}>Descargar archivo</button></div>},
    ]}/>}
  </section>;
}
