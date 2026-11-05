import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ActivosHsePanel } from '../components/ActivosHsePanel';
import { ChecklistsHsePanel } from '../components/ChecklistsHsePanel';
import { ErpPageHeader } from '../components/erp/ErpFeedback';
import { useErpConfirmation } from '../components/erp/useErpConfirmation';
import './ActivosHsePage.css';

export function ActivosHsePage(){
  const [params,setParams]=useSearchParams();
  const [ocupado,setOcupado]=useState(false);
  const [sucio,setSucio]=useState(false);
  const {request,dialog}=useErpConfirmation();
  const tab=params.get('tab')==='checklists'?'checklists':'activos';
  async function cambiar(destino:string){
    if(ocupado||tab===destino)return;
    if(sucio&&!await request({title:'Cambiar sección HSE',confirmLabel:'Cambiar sección',body:<p>Hay una edición sin guardar. Al cambiar de sección se descartarán sus datos.</p>}))return;
    setSucio(false);setParams(actual=>{const siguiente=new URLSearchParams(actual);siguiente.set('tab',destino);return siguiente;});
  }
  return <div className="erp-page activos-hse-page">{dialog}<ErpPageHeader title="Activos y checklists" module="HSE" description="Control de activos, asignaciones operativas y versiones de inspección."/>
    <nav className="hse-tabs" aria-label="Secciones de activos HSE"><button type="button" className="erp-button" aria-pressed={tab==='activos'} disabled={ocupado} onClick={()=>void cambiar('activos')}>Activos y asignaciones</button><button type="button" className="erp-button" aria-pressed={tab==='checklists'} disabled={ocupado} onClick={()=>void cambiar('checklists')}>Checklists</button></nav>
    {tab==='activos'?<ActivosHsePanel onBusy={setOcupado} onDirty={setSucio}/>:<ChecklistsHsePanel onBusy={setOcupado} onDirty={setSucio}/>}
  </div>;
}
