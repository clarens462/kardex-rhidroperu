import { useEffect, useState } from 'react';
import { buscarProductosCompra } from '../api/compras';
import type { CompraProducto } from '../types/compra';
import { mensajeApi } from '../api/client';
import { ErpField } from './erp/ErpForm';
import { ErpState } from './erp/ErpFeedback';

/** Reuse the existing inventory catalogue/search contract in HSE forms. */
export function ProductoInventarioField({value,onChange,disabled=false,label='Producto de inventario',selectedLabel}: {
  value:number|null;onChange:(id:number|null)=>void;disabled?:boolean;label?:string;selectedLabel?:string;
}){
  const [buscar,setBuscar]=useState('');
  const [items,setItems]=useState<CompraProducto[]>([]);
  const [seleccion,setSeleccion]=useState<CompraProducto|null>(null);
  const [cargando,setCargando]=useState(true);
  const [error,setError]=useState('');
  const [version,setVersion]=useState(0);
  useEffect(()=>{
    let vigente=true;
    const timer=window.setTimeout(()=>{
      void buscarProductosCompra(buscar.trim()).then(lista=>{if(vigente)setItems(lista);})
        .catch(e=>{if(vigente)setError(mensajeApi(e,'No se pudo consultar el catálogo de productos.'));})
        .finally(()=>{if(vigente)setCargando(false);});
    },250);
    return()=>{vigente=false;window.clearTimeout(timer);};
  },[buscar,version]);
  return <div className="hse-producto-field"><ErpField label={`Buscar ${label.toLocaleLowerCase('es')}`} hint="Hasta 50 resultados del catálogo autorizado. Busca por código, descripción o marca."><input type="search" maxLength={100} disabled={disabled} value={buscar} onChange={event=>{setBuscar(event.target.value);setItems([]);setError('');setCargando(true);}}/></ErpField>
    {error&&<ErpState kind="error" title="Catálogo no disponible" description={error} onRetry={()=>{setError('');setCargando(true);setVersion(v=>v+1);}}/>}
    <ErpField label={label}><select value={value??''} disabled={disabled||cargando} onChange={event=>{const id=event.target.value ? Number(event.target.value) : null;setSeleccion(items.find(item=>item.id===id)??null);onChange(id);}}><option value="">Sin producto asociado</option>{value!==null&&!items.some(item=>item.id===value)&&<option value={value}>{seleccion?.id===value?`${seleccion.codigo} · ${seleccion.descripcion}`:selectedLabel||`Producto vinculado #${value}`}</option>}{items.map(item=><option key={item.id} value={item.id}>{item.codigo} · {item.descripcion} · {item.unidad}</option>)}</select></ErpField>
    {cargando&&<p role="status">Consultando productos…</p>}{!cargando&&!error&&items.length===0&&<p role="status">No hay productos para esta búsqueda.</p>}
  </div>;
}
