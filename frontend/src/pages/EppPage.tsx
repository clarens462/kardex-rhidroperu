import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { EppCatalogos } from '../components/EppCatalogos';
import { EppDotacion } from '../components/EppDotacion';
import { EppDevoluciones } from '../components/EppDevoluciones';
import { ErpPageHeader } from '../components/erp/ErpFeedback';
import { useErpConfirmation } from '../components/erp/useErpConfirmation';
import './EppPage.css';

export function EppPage(){
  const [params,setParams]=useSearchParams();
  const [ocupado,setOcupado]=useState(false);
  const [sucio,setSucio]=useState(false);
  const {request,dialog}=useErpConfirmation();
  const tab=params.get('tab')==='devoluciones'?'devoluciones':params.get('tab')==='tipos'?'tipos':params.get('tab')==='productos'?'productos':'dotacion';
  async function cambiar(destino:string){
    if(ocupado||tab===destino)return;
    if(sucio&&!await request({title:'Cambiar sección EPP',confirmLabel:'Cambiar sección',body:<p>Hay datos sin guardar en esta sección. Al continuar se descartará la edición o selección pendiente.</p>}))return;
    setSucio(false);setParams(actual=>{const siguiente=new URLSearchParams(actual);siguiente.set('tab',destino);return siguiente;});
  }
  return <div className="erp-page epp-page">{dialog}<ErpPageHeader title="Equipos de protección personal" module="HSE" description="Catálogos, dotación por trabajador y entregas con trazabilidad."/>
    <nav className="epp-tabs" aria-label="Secciones de equipos de protección"><button type="button" className="erp-button" aria-pressed={tab==='dotacion'} disabled={ocupado} onClick={()=>void cambiar('dotacion')}>Dotación y entregas</button><button type="button" className="erp-button" aria-pressed={tab==='tipos'} disabled={ocupado} onClick={()=>void cambiar('tipos')}>Tipos EPP</button><button type="button" className="erp-button" aria-pressed={tab==='productos'} disabled={ocupado} onClick={()=>void cambiar('productos')}>Productos EPP</button><button type="button" className="erp-button" aria-pressed={tab==='devoluciones'} disabled={ocupado} onClick={()=>void cambiar('devoluciones')}>Devoluciones e inspección</button></nav>
    {tab==='devoluciones'?<EppDevoluciones onBusy={setOcupado} onDirty={setSucio}/>:tab==='dotacion'?<EppDotacion onBusy={setOcupado} onDirty={setSucio}/>:<EppCatalogos key={tab} modo={tab} onBusy={setOcupado} onDirty={setSucio}/>}
  </div>;
}
