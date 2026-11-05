import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { crearProductoCompra, crearProveedorCompra } from '../api/compras';
import { mensajeApi } from '../api/client';
import type { CompraProducto, CompraProveedor } from '../types/compra';
import { ErpConfirmationDialog, ErpState } from './erp/ErpFeedback';
import { ErpField, ErpFormSection } from './erp/ErpForm';
import { UnidadCampo } from './UnidadCampo';
import { useCapacidadesConfiguracion } from '../hooks/useCapacidadesConfiguracion';
import './ComprasAltaRapida.css';
import { categoriasProveedor } from '../types/proveedorOferta';
import type { CategoriaProveedor } from '../types/proveedorOferta';

interface ProveedorProps {abierto:boolean;onCerrar:()=>void;onCreado:(proveedor:CompraProveedor)=>void;mostrarOferta?:boolean;ofertaDisponible?:boolean}
interface ProductoProps {abierto:boolean;unidades:string[];onCerrar:()=>void;onCreado:(producto:CompraProducto)=>void}

export function NuevoProveedorModal(props:ProveedorProps){return props.abierto?<ProveedorFormulario {...props}/>:null;}
export function NuevoProductoModal(props:ProductoProps){return props.abierto?<ProductoFormulario {...props}/>:null;}

function ProveedorFormulario({onCerrar,onCreado,mostrarOferta=false,ofertaDisponible=false}:ProveedorProps){
  const [razon,setRazon]=useState('');
  const [ruc,setRuc]=useState('');
  const [categorias,setCategorias]=useState<CategoriaProveedor[]>([]);
  const [detalle,setDetalle]=useState('');
  const ofertaPendiente=mostrarOferta&&!ofertaDisponible&&(categorias.length>0||!!detalle.trim());
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const lock=useRef(false),form=useRef<HTMLFormElement>(null),errorRef=useRef<HTMLDivElement>(null);
  useEffect(()=>{if(error)errorRef.current?.focus();},[error]);
  async function guardar(event:FormEvent<HTMLFormElement>){
    event.preventDefault();if(lock.current)return;
    if(ofertaPendiente){setError('El registro de productos y servicios todavía no está habilitado.');return;}
    if(razon.trim().length<2){setError('Ingresa una razón social de al menos dos caracteres.');return;}
    lock.current=true;setBusy(true);setError('');
    try{const proveedor=await crearProveedorCompra({razon_social:razon.trim(),ruc:ruc.trim()||null,...(mostrarOferta&&ofertaDisponible?{categorias_oferta:categorias,detalle_oferta:detalle.trim()||null}:{})});onCreado(proveedor);onCerrar();}
    catch(e){setError(mensajeApi(e,'No se pudo registrar el proveedor. Revisa los datos antes de reintentar.'));}
    finally{lock.current=false;setBusy(false);}
  }
  return <ErpConfirmationDialog open title="Nuevo proveedor" destructive={false} busy={busy} confirmDisabled={ofertaPendiente} confirmLabel="Guardar proveedor" onConfirm={()=>form.current?.requestSubmit()} onCancel={()=>{if(!lock.current)onCerrar();}}>
    <form ref={form} className="compras-alta-form" onSubmit={guardar}>
      <ErpFormSection title="Datos del proveedor" description="El registro quedará disponible en el catálogo de tu empresa.">
        <fieldset disabled={busy}><legend className="sr-only">Datos del proveedor</legend>
          <ErpField label="Razón social" required><input required minLength={2} maxLength={200} value={razon} onChange={e=>setRazon(e.target.value)} autoComplete="organization"/></ErpField>
          <ErpField label="RUC" hint="Opcional. Si se indica, debe tener exactamente 11 dígitos."><input type="text" inputMode="numeric" pattern="[0-9]{11}" maxLength={11} value={ruc} onChange={e=>setRuc(e.target.value)} autoComplete="off"/></ErpField>
        </fieldset>
      </ErpFormSection>
      {mostrarOferta&&<ErpFormSection title="Productos o servicios que ofrece" description="Selecciona todas las categorías que correspondan y detalla los suministros concretos.">
        {!ofertaDisponible&&<p className="supplier-offer-notice" role="status">Esta sección está pendiente de habilitación. Puedes revisarla; el guardado de esta información aún no está disponible.</p>}
        <fieldset className="supplier-offer-options" disabled={busy}><legend>Categorías de oferta</legend>
          {categoriasProveedor.map(([code,label])=><label key={code}><input type="checkbox" name="categorias_oferta" value={code} checked={categorias.includes(code)} onChange={e=>setCategorias(current=>e.target.checked?[...new Set([...current,code])]:current.filter(c=>c!==code))}/><span>{label}</span></label>)}
        </fieldset>
        <ErpField label="Suministros o servicios concretos" required={categorias.includes('OTROS')} hint="Por ejemplo: cascos, guantes dieléctricos, rodamientos o reparación de motores. Otros requiere una descripción."><textarea maxLength={1500} rows={3} value={detalle} disabled={busy} onChange={e=>setDetalle(e.target.value)}/></ErpField>
      </ErpFormSection>}
      {error&&<div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="Revisa el proveedor" description={error}/></div>}
    </form>
  </ErpConfirmationDialog>;
}

function ProductoFormulario({unidades,onCerrar,onCreado}:ProductoProps){
  const caps=useCapacidadesConfiguracion();
  const [codigo,setCodigo]=useState(''),[descripcion,setDescripcion]=useState(''),[marca,setMarca]=useState('');
  const [unidad,setUnidad]=useState(()=>unidades.find(u=>u.toUpperCase()==='UND')||unidades[0]||'');
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const lock=useRef(false),form=useRef<HTMLFormElement>(null),errorRef=useRef<HTMLDivElement>(null);
  useEffect(()=>{if(error)errorRef.current?.focus();},[error]);
  async function guardar(event:FormEvent<HTMLFormElement>){
    event.preventDefault();if(lock.current)return;
    if(!codigo.trim()||descripcion.trim().length<2||!unidad.trim()){setError('Completa código, descripción y unidad de medida.');return;}
    lock.current=true;setBusy(true);setError('');
    try{const producto=await crearProductoCompra({codigo:codigo.trim(),descripcion:descripcion.trim(),marca:marca.trim()||null,unidad:unidad.trim()});onCreado(producto);onCerrar();}
    catch(e){setError(mensajeApi(e,'No se pudo registrar el producto. Revisa los datos antes de reintentar.'));}
    finally{lock.current=false;setBusy(false);}
  }
  return <ErpConfirmationDialog open title="Nuevo producto" destructive={false} busy={busy} confirmLabel="Guardar producto" onConfirm={()=>form.current?.requestSubmit()} onCancel={()=>{if(!lock.current)onCerrar();}}>
    <form ref={form} className="compras-alta-form" onSubmit={guardar}>
      <ErpFormSection title="Identificación del producto" description="Crear el catálogo no registra una compra ni añade cantidades al stock.">
        <fieldset disabled={busy}><legend className="sr-only">Datos del producto</legend>
          <ErpField label="Código" required><input required maxLength={50} value={codigo} onChange={e=>setCodigo(e.target.value)} autoComplete="off"/></ErpField>
          <ErpField label="Descripción" required><input required minLength={2} maxLength={300} value={descripcion} onChange={e=>setDescripcion(e.target.value)}/></ErpField>
          {unidades.length?<UnidadCampo label="Unidad de medida" unidades={unidades} value={unidad} onChange={setUnidad} puedeCrear={caps?.['catalogos.unidades.gestionar']===true}/>:<ErpField label="Unidad de medida" required><input required maxLength={30} value={unidad} onChange={e=>setUnidad(e.target.value)} placeholder="Ej. UND"/></ErpField>}
          <ErpField label="Marca" hint="Opcional."><input maxLength={100} value={marca} onChange={e=>setMarca(e.target.value)}/></ErpField>
        </fieldset>
      </ErpFormSection>
      {error&&<div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="Revisa el producto" description={error}/></div>}
    </form>
  </ErpConfirmationDialog>;
}
