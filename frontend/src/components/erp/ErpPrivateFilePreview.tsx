import { useEffect, useId, useRef } from 'react';
import { ErpState } from './ErpFeedback';
import './ErpPrivateFilePreview.css';

/** The caller fetches an authenticated blob and owns/revokes its temporary URL. */
export function ErpPrivateFilePreview({file,onClose}: {file:{url:string;name:string;mime:string}|null;onClose:()=>void}){
  const ref=useRef<HTMLDialogElement>(null);
  const closeRef=useRef<HTMLButtonElement>(null);
  const title=useId();
  useEffect(()=>{
    const dialog=ref.current;if(!dialog)return;
    if(file&&!dialog.open){dialog.showModal();closeRef.current?.focus();}
    if(!file&&dialog.open)dialog.close();
  },[file]);
  return <dialog ref={ref} className="erp-dialog erp-private-file-preview" aria-labelledby={title} onCancel={event=>{event.preventDefault();onClose();}}>
    <header className="erp-dialog-header"><h2 id={title}>{file?.name||'Vista previa de archivo'}</h2><button ref={closeRef} type="button" className="erp-button" onClick={onClose} aria-label="Cerrar vista de archivo">Cerrar</button></header>
    <div className="erp-dialog-body">{file&&file.url.startsWith('blob:')?(file.mime==='application/pdf'?<iframe title={`Vista previa de ${file.name}`} src={file.url} referrerPolicy="no-referrer"/>:file.mime==='image/png'||file.mime==='image/jpeg'?<img src={file.url} alt={`Evidencia: ${file.name}`} referrerPolicy="no-referrer"/>:<ErpState kind="error" title="Formato sin vista previa" description="Descarga el archivo desde su listado para abrirlo."/>):null}</div>
    <footer className="erp-dialog-actions"><button type="button" className="erp-button" onClick={onClose}>Cerrar vista</button></footer>
  </dialog>;
}
