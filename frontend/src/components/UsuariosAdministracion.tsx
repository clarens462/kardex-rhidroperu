import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { useAuth } from '../auth/AuthContext';
import type { RolUsuario, Usuario } from '../types/auth';
import { cambiarEstadoUsuario, crearUsuario, listarUsuarios, listarAreasUsuario } from '../api/usuarios';
import { obtenerProveedoresCompra } from '../api/compras';
import type { CompraProveedor } from '../types/compra';
import type { AreaUsuario } from '../api/usuarios';
import { CompraCombobox } from './compras/CompraCombobox';
import { mensajeApi } from '../api/client';
import { ErpDataTable } from './erp/ErpDataTable';
import { ErpField, ErpFormActions, ErpFormSection } from './erp/ErpForm';
import { ErpPageHeader, ErpState, ErpStatusBadge } from './erp/ErpFeedback';
import { useErpConfirmation } from './erp/useErpConfirmation';
import './UsuariosAdministracion.css';

const roles:Record<RolUsuario,string>={CONSULTA:'Consulta',ALMACEN:'Almacén',HSE:'HSE',CONTABILIDAD:'Contabilidad',PROVEEDOR:'Proveedor',ADMIN:'Administrador'};
export function UsuariosAdministracion({onBusy}:{onBusy:(busy:boolean)=>void}){
  const {usuario}=useAuth();
  const [lista,setLista]=useState<Usuario[]>([]),[cargando,setCargando]=useState(true),[version,setVersion]=useState(0),[errorListado,setErrorListado]=useState('');
  const [mostrar,setMostrar]=useState(false),[formVersion,setFormVersion]=useState(0),[rol,setRol]=useState<RolUsuario>('CONSULTA');
  const [proveedores,setProveedores]=useState<{items:CompraProveedor[];error:string;loaded:boolean}>({items:[],error:'',loaded:false});
  const [proveedorVersion,setProveedorVersion]=useState(0);
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[aviso,setAviso]=useState('');
  const lock=useRef(false),mounted=useRef(true),errorRef=useRef<HTMLDivElement>(null);
  const {request,dialog}=useErpConfirmation();
  const [areas,setAreas]=useState<{items:AreaUsuario[];loaded:boolean;error:string}>({items:[],loaded:false,error:''});
  const [areaVersion,setAreaVersion]=useState(0),[areaId,setAreaId]=useState<number|null>(null),[areaQuery,setAreaQuery]=useState('');
  useEffect(()=>{
    if(!mostrar)return;
    let active=true;
    void listarAreasUsuario().then(items=>{if(active)setAreas({items,loaded:true,error:''});}).catch(e=>{if(active)setAreas({items:[],loaded:true,error:mensajeApi(e)});});
    return()=>{active=false;};
  },[mostrar,areaVersion]);
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
  useEffect(()=>{if(error)errorRef.current?.focus();},[error]);
  useEffect(()=>{let activo=true;void listarUsuarios().then(items=>{if(activo){setLista(items);setErrorListado('');}}).catch(e=>{if(activo)setErrorListado(mensajeApi(e));}).finally(()=>{if(activo)setCargando(false);});return()=>{activo=false;};},[version]);
  useEffect(()=>{
    if(rol!=='PROVEEDOR'||!mostrar)return;
    let activo=true;void obtenerProveedoresCompra().then(items=>{if(activo)setProveedores({items,error:'',loaded:true});}).catch(e=>{if(activo)setProveedores({items:[],error:mensajeApi(e),loaded:true});});return()=>{activo=false;};
  },[rol,mostrar,proveedorVersion]);
  function ocupado(value:boolean){setBusy(value);onBusy(value);}
  function recargar(){setCargando(true);setVersion(v=>v+1);}
  async function registrar(event:FormEvent<HTMLFormElement>){
    event.preventDefault();if(lock.current)return;
    const values=new FormData(event.currentTarget);
    const datos={username:String(values.get('username')||'').trim(),nombre:String(values.get('nombre')||'').trim(),email:String(values.get('email')||'').trim()||null,password:String(values.get('password')||''),rol,area_organizacional_id:areaId??0,proveedor_id:rol==='PROVEEDOR'?Number(values.get('proveedor')):null};
    if(!datos.username||datos.nombre.length<2||!Number.isSafeInteger(datos.area_organizacional_id)||datos.area_organizacional_id<1){setError('Completa el usuario, nombre y área organizacional válida.');return;}
    if(!areas.loaded||areas.error||!areas.items.some(a=>a.id===areaId)){setError('Selecciona un área organizacional autorizada de la lista.');return;}
    if(rol==='PROVEEDOR'&&(!datos.proveedor_id||!proveedores.loaded||proveedores.error)){setError('Selecciona un proveedor autorizado antes de continuar.');return;}
    lock.current=true;ocupado(true);setError('');setAviso('');
    try{
      if(!await request({title:'Crear cuenta de usuario',confirmLabel:'Confirmar usuario',body:<><p><strong>{datos.nombre}</strong> · {datos.username}</p><p>Rol: {roles[rol]} · Área organizacional: {areas.items.find(a=>a.id===areaId)?.nombre}</p>{rol==='PROVEEDOR'&&<p>Proveedor: {proveedores.items.find(p=>p.id===datos.proveedor_id)?.razon_social}</p>}<p>La cuenta se creará en tu empresa. Sus accesos dependerán de los permisos y asignaciones vigentes.</p></>}))return;
      const creado=await crearUsuario(datos);if(!mounted.current)return;
      setLista(prev=>[...prev.filter(u=>u.id!==creado.id),creado]);setMostrar(false);setFormVersion(v=>v+1);setRol('CONSULTA');setAviso(`Usuario ${creado.username} creado correctamente. ID ${creado.id}.`);recargar();
    }catch(e){if(mounted.current)setError(mensajeApi(e,'No se pudo crear la cuenta. Revisa el listado antes de reintentar.'));}
    finally{datos.password='';lock.current=false;if(mounted.current)ocupado(false);}
  }
  async function estado(item:Usuario){
    if(lock.current||item.id===usuario?.id)return;lock.current=true;ocupado(true);setError('');setAviso('');
    try{
      const activo=!item.activo;
      if(!await request({title:activo?'Activar usuario':'Desactivar usuario',confirmLabel:activo?'Confirmar activación':'Confirmar desactivación',destructive:!activo,body:<><p>{item.nombre} · {item.username} · {roles[item.rol]||item.rol}</p><p>Estado: {item.activo?'Activo':'Inactivo'} → {activo?'Activo':'Inactivo'}</p><p>La operación queda registrada en auditoría. Se conservan sus referencias e historial.</p></>}))return;
      const actualizado=await cambiarEstadoUsuario(item.id,activo);if(!mounted.current)return;
      setLista(prev=>prev.map(u=>u.id===actualizado.id?actualizado:u));setAviso(`Usuario ${actualizado.username}: ${actualizado.activo?'activo':'inactivo'}.`);
    }catch(e){if(mounted.current)setError(mensajeApi(e,'No se pudo cambiar el estado del usuario.'));}
    finally{lock.current=false;if(mounted.current)ocupado(false);}
  }

  return <section className="usuarios-admin">
    {dialog}<ErpPageHeader level={2} title="Usuarios de tu empresa" description="Cuentas, roles y referencias de área organizacional. Los permisos y proyectos conservan su configuración vigente." actions={<><button type="button" className="erp-button" disabled={busy||cargando} onClick={recargar}>Actualizar usuarios</button><button type="button" className="erp-button erp-button-primary" disabled={busy} onClick={()=>{setMostrar(value=>!value);setError('');setFormVersion(v=>v+1);setRol('CONSULTA');setAreaId(null);setAreaQuery('');}}>{mostrar?'Cerrar alta de usuario':'Nuevo usuario'}</button></>}/>
    {error&&<div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="Revisa la cuenta" description={error}/></div>}{aviso&&<p role="status">{aviso}</p>}
    {mostrar&&<form key={formVersion} className="usuarios-alta" onSubmit={registrar}><ErpFormSection title="Crear usuario" description="Completa una cuenta individual de tu empresa."><fieldset disabled={busy}>
      <ErpField label="Nombre completo" required><input required name="nombre" minLength={2} maxLength={150} autoComplete="name"/></ErpField>
      <ErpField label="Nombre de usuario" required hint="Entre 3 y 50 caracteres, sin espacios."><input required name="username" minLength={3} maxLength={50} pattern="[^\s]+" autoComplete="off"/></ErpField>
      <ErpField label="Correo electrónico"><input type="email" name="email" maxLength={150} autoComplete="email"/></ErpField>
      <ErpField label="Contraseña inicial" required hint="Entre 8 y 128 caracteres."><input required name="password" type="password" minLength={8} maxLength={128} autoComplete="new-password"/></ErpField>
      <ErpField label="Rol de la cuenta" required><select required name="rol" value={rol} onChange={e=>setRol(e.target.value as RolUsuario)}>{Object.entries(roles).map(([value,label])=><option value={value} key={value}>{label}</option>)}</select></ErpField>
      <CompraCombobox label="Área organizacional" required value={areaQuery} loading={!areas.loaded} error={areas.error||undefined} placeholder="Buscar área por nombre o código"
        onChange={value=>{setAreaQuery(value);setAreaId(null);}}
        options={areas.items.filter(a=>`${a.nombre} ${a.codigo}`.toLocaleLowerCase('es').includes(areaQuery.toLocaleLowerCase('es'))).map(a=>({id:a.id,label:a.nombre,detail:a.codigo}))}
        onSelect={id=>{setAreaId(id);setAreaQuery(areas.items.find(a=>a.id===id)?.nombre||'');}} />
      {rol==='PROVEEDOR'&&<ErpField label="Proveedor vinculado" required><select name="proveedor" required disabled={!proveedores.loaded||!!proveedores.error}><option value="">Selecciona un proveedor</option>{proveedores.items.map(p=><option key={p.id} value={p.id}>{p.razon_social}</option>)}</select></ErpField>}
    </fieldset>{areas.error&&<ErpState kind="error" title="Áreas no disponibles" description="No se pudo consultar el catálogo autorizado. Reintenta o solicita acceso al responsable de usuarios." onRetry={()=>{setAreas({items:[],loaded:false,error:''});setAreaId(null);setAreaVersion(v=>v+1);}}/>}{areas.loaded&&!areas.error&&!areas.items.length&&<ErpState kind="empty" title="Sin áreas activas disponibles" description="El responsable de tu empresa debe preparar un área organizacional antes de crear cuentas."/>}{rol==='PROVEEDOR'&&proveedores.error&&<ErpState kind="error" title="Proveedores no disponibles" description={proveedores.error} onRetry={()=>setProveedorVersion(v=>v+1)}/>}<ErpFormActions><button type="submit" className="erp-button erp-button-primary" disabled={busy||!areas.loaded||!!areas.error||!areas.items.length}>Revisar alta de usuario</button></ErpFormActions></ErpFormSection></form>}
    {cargando&&lista.length===0?<ErpState kind="loading" title="Cargando usuarios…"/>:errorListado?<ErpState kind="error" title="No se pudo actualizar usuarios" description={errorListado} onRetry={recargar}/>:<div className="erp-card"><ErpDataTable rows={lista} rowKey={u=>u.id} caption="Usuarios autorizados de la empresa" searchText={u=>`${u.nombre} ${u.username} ${u.rol} ${u.email||''}`} searchLabel="Buscar usuarios" columns={[
      {key:'nombre',label:'Nombre / usuario',value:u=>u.nombre,render:u=><><strong>{u.nombre}</strong><small>{u.username} · ID {u.id}</small><small>{u.email||'Sin correo'}</small></>},
      {key:'rol',label:'Rol',value:u=>u.rol,render:u=><>{roles[u.rol]||u.rol}<small>{u.rol} · ID {u.rol_id??'Sin referencia'}</small></>},
      {key:'area',label:'Área organizacional',render:u=>u.area_organizacional_id===null?'Sin área asignada':`#${u.area_organizacional_id}`},
      {key:'proveedor',label:'Proveedor',render:u=>u.proveedor_id===null?'No aplica':`#${u.proveedor_id}`},
      {key:'estado',label:'Estado',value:u=>u.activo?1:0,render:u=><ErpStatusBadge tone={u.activo?'success':'neutral'}>{u.activo?'Activo':'Inactivo'}</ErpStatusBadge>},
      {key:'acciones',label:'Acciones',render:u=>u.id===usuario?.id?<span>Tu sesión actual</span>:<button type="button" className="erp-button" disabled={busy} onClick={()=>void estado(u)}>{u.activo?'Desactivar usuario':'Activar usuario'}</button>},
    ]}/></div>}
  </section>;
}
