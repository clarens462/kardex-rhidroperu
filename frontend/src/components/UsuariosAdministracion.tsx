import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { useAuth } from '../auth/AuthContext';
import type { RolUsuario, Usuario } from '../types/auth';
import { cambiarEstadoUsuario, cambiarRolUsuario, configurarCapacidadesUsuario, crearUsuario, listarUsuarios, listarAreasUsuario, obtenerCapacidadesUsuario, restablecerClaveUsuario } from '../api/usuarios';
import { obtenerProveedoresCompra } from '../api/compras';
import type { CompraProveedor } from '../types/compra';
import type { AreaUsuario, CapacidadesUsuario, ClaveTemporal } from '../api/usuarios';
import { CompraCombobox } from './compras/CompraCombobox';
import { mensajeApi } from '../api/client';
import { ErpDataTable } from './erp/ErpDataTable';
import { ErpField, ErpFormActions, ErpFormSection } from './erp/ErpForm';
import { ErpPageHeader, ErpState, ErpStatusBadge } from './erp/ErpFeedback';
import { ErpTaskDialog } from './erp/ErpTaskDialog';
import { useErpConfirmation } from './erp/useErpConfirmation';
import './UsuariosAdministracion.css';

const roles:Record<RolUsuario,string>={CONSULTA:'Consulta',ALMACEN:'Almacén',HSE:'HSE',CONTABILIDAD:'Contabilidad',PROVEEDOR:'Proveedor',ADMIN:'Administrador'};
// Cambiar rol, permisos adicionales y restablecer contraseña se abren en un modal (ErpTaskDialog): la tabla conserva su posición.
type Gestion={tipo:'rol';usuario:Usuario;rol:RolUsuario;proveedorId:number|null;error:string}|{tipo:'capacidades';usuario:Usuario;datos:CapacidadesUsuario|null;sel:string[];error:string}
  |{tipo:'clave';usuario:Usuario;resultado:ClaveTemporal|null;error:string};
const asignadas=(d:CapacidadesUsuario|null)=>d ? d.capacidades.filter(c=>c.asignada).map(c=>c.codigo) : [];
const mismas=(a:string[],b:string[])=>a.length===b.length&&a.every(x=>b.includes(x));
export function UsuariosAdministracion({onBusy}:{onBusy:(busy:boolean)=>void}){
  const {usuario}=useAuth();
  const [lista,setLista]=useState<Usuario[]>([]),[cargando,setCargando]=useState(true),[version,setVersion]=useState(0),[errorListado,setErrorListado]=useState('');
  const [mostrar,setMostrar]=useState(false),[formVersion,setFormVersion]=useState(0),[rol,setRol]=useState<RolUsuario>('CONSULTA');
  const [proveedores,setProveedores]=useState<{items:CompraProveedor[];error:string;loaded:boolean}>({items:[],error:'',loaded:false});
  const [proveedorVersion,setProveedorVersion]=useState(0);
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[aviso,setAviso]=useState('');
  const [gestion,setGestion]=useState<Gestion|null>(null);
  const lock=useRef(false),mounted=useRef(true),errorRef=useRef<HTMLDivElement>(null);
  const {request,dialog}=useErpConfirmation();
  const enModal=useErpConfirmation(true);   // la confirmación del cambio de rol queda dentro del mismo modal
  const [areas,setAreas]=useState<{items:AreaUsuario[];loaded:boolean;error:string}>({items:[],loaded:false,error:''});
  const [areaVersion,setAreaVersion]=useState(0),[areaId,setAreaId]=useState<number|null>(null),[areaQuery,setAreaQuery]=useState('');
  const necesitaProveedores=(rol==='PROVEEDOR'&&mostrar)||(gestion?.tipo==='rol'&&gestion.rol==='PROVEEDOR');
  useEffect(()=>{
    if(!mostrar)return;
    let active=true;
    void listarAreasUsuario().then(items=>{if(active)setAreas({items,loaded:true,error:''});}).catch(e=>{if(active)setAreas({items:[],loaded:true,error:mensajeApi(e)});});
    return()=>{active=false;};
  },[mostrar,areaVersion]);
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
  useEffect(()=>{if(error)errorRef.current?.focus();},[error]);
  useEffect(()=>{if(!aviso)return;const t=window.setTimeout(()=>setAviso(''),8000);return()=>window.clearTimeout(t);},[aviso]);
  useEffect(()=>{let activo=true;void listarUsuarios().then(items=>{if(activo){setLista(items);setErrorListado('');}}).catch(e=>{if(activo)setErrorListado(mensajeApi(e));}).finally(()=>{if(activo)setCargando(false);});return()=>{activo=false;};},[version]);
  useEffect(()=>{
    if(!necesitaProveedores)return;
    let activo=true;void obtenerProveedoresCompra().then(items=>{if(activo)setProveedores({items,error:'',loaded:true});}).catch(e=>{if(activo)setProveedores({items:[],error:mensajeApi(e),loaded:true});});return()=>{activo=false;};
  },[necesitaProveedores,proveedorVersion]);
  function ocupado(value:boolean){setBusy(value);onBusy(value);}
  function recargar(){setCargando(true);setVersion(v=>v+1);}
  function reemplazar(actualizado:Usuario){setLista(prev=>prev.map(u=>u.id===actualizado.id ? actualizado : u));}
  async function registrar(event:FormEvent<HTMLFormElement>){
    event.preventDefault();if(lock.current)return;
    const values=new FormData(event.currentTarget);
    const datos={username:String(values.get('username')||'').trim(),nombre:String(values.get('nombre')||'').trim(),email:String(values.get('email')||'').trim()||null,password:String(values.get('password')||''),rol,area_organizacional_id:areaId??0,proveedor_id:rol==='PROVEEDOR'?Number(values.get('proveedor')):null,exigir_cambio_clave:values.get('exigir')==='on'};
    if(!datos.username||datos.nombre.length<2||!Number.isSafeInteger(datos.area_organizacional_id)||datos.area_organizacional_id<1){setError('Completa el usuario, nombre y área organizacional válida.');return;}
    if(!areas.loaded||areas.error||!areas.items.some(a=>a.id===areaId)){setError('Selecciona un área organizacional autorizada de la lista.');return;}
    if(rol==='PROVEEDOR'&&(!datos.proveedor_id||!proveedores.loaded||proveedores.error)){setError('Selecciona un proveedor autorizado antes de continuar.');return;}
    lock.current=true;ocupado(true);setError('');setAviso('');
    try{
      if(!await request({title:'Crear cuenta de usuario',confirmLabel:'Confirmar usuario',body:<><p><strong>{datos.nombre}</strong> · {datos.username}</p><p>Rol: {roles[rol]} · Área organizacional: {areas.items.find(a=>a.id===areaId)?.nombre}</p>{rol==='PROVEEDOR'&&<p>Proveedor: {proveedores.items.find(p=>p.id===datos.proveedor_id)?.razon_social}</p>}<p>La cuenta se creará en tu organización.{datos.exigir_cambio_clave?' Deberá cambiar la contraseña inicial en su primer ingreso.':''}</p></>}))return;
      const creado=await crearUsuario(datos);if(!mounted.current)return;
      setLista(prev=>[...prev.filter(u=>u.id!==creado.id),creado]);setMostrar(false);setFormVersion(v=>v+1);setRol('CONSULTA');setAviso(`Usuario ${creado.username} creado correctamente. ID ${creado.id}.`);recargar();
    }catch(e){if(mounted.current)setError(mensajeApi(e,'No se pudo crear la cuenta. Revisa el listado antes de reintentar.'));}
    finally{datos.password='';lock.current=false;if(mounted.current)ocupado(false);}
  }
  async function estado(item:Usuario){
    if(lock.current||item.id===usuario?.id)return;lock.current=true;ocupado(true);setError('');setAviso('');
    try{
      const activo=!item.activo;
      if(!await request({title:activo?'Activar usuario':'Desactivar usuario',confirmLabel:activo?'Confirmar activación':'Confirmar desactivación',destructive:!activo,body:<><p>{item.nombre} · {item.username} · {roles[item.rol]||item.rol}</p><p>Estado: {item.activo?'Activo':'Inactivo'} → {activo?'Activo':'Inactivo'}</p><p>La operación queda registrada en auditoría. Se conservan sus referencias e historial.{activo?'':' Sus sesiones abiertas se cierran.'}</p></>}))return;
      const actualizado=await cambiarEstadoUsuario(item.id,activo);if(!mounted.current)return;
      reemplazar(actualizado);setAviso(`Usuario ${actualizado.username}: ${actualizado.activo?'activo':'inactivo'}.`);
    }catch(e){if(mounted.current)setError(mensajeApi(e,'No se pudo cambiar el estado del usuario.'));}
    finally{lock.current=false;if(mounted.current)ocupado(false);}
  }
  async function guardarRol(){
    if(gestion?.tipo!=='rol'||lock.current)return;
    const {usuario:item,rol:nuevo,proveedorId}=gestion;
    if(nuevo==='PROVEEDOR'&&!proveedorId){setGestion({...gestion,error:'Selecciona el proveedor de la organización que representa esta cuenta.'});return;}
    lock.current=true;ocupado(true);setGestion({...gestion,error:''});setAviso('');
    try{
      if(!await enModal.request({title:'Confirmar cambio de rol',confirmLabel:'Confirmar cambio de rol',body:<><p>{item.nombre} · {item.username}</p><p>Rol: {roles[item.rol]||item.rol} → {roles[nuevo]}</p><p>Sus sesiones abiertas se cierran y la próxima vez ingresará con los permisos del nuevo rol.{nuevo==='ADMIN'?' Un administrador gestiona usuarios, roles y la configuración SUNAT de la organización.':''}</p></>}))return;
      const actualizado=await cambiarRolUsuario(item.id,nuevo,nuevo==='PROVEEDOR'?proveedorId:null);if(!mounted.current)return;
      reemplazar(actualizado);setGestion(null);setAviso(`Usuario ${actualizado.username}: rol ${roles[actualizado.rol]||actualizado.rol}.`);
    }catch(e){if(mounted.current)setGestion(g=>g?.tipo==='rol'?{...g,error:mensajeApi(e,'No se pudo cambiar el rol.')}:g);}
    finally{lock.current=false;if(mounted.current)ocupado(false);}
  }
  async function abrirCapacidades(item:Usuario){
    setError('');setAviso('');setGestion({tipo:'capacidades',usuario:item,datos:null,sel:[],error:''});
    try{const datos=await obtenerCapacidadesUsuario(item.id);if(mounted.current)setGestion({tipo:'capacidades',usuario:item,datos,sel:datos.capacidades.filter(c=>c.asignada).map(c=>c.codigo),error:''});}
    catch(e){if(mounted.current)setGestion({tipo:'capacidades',usuario:item,datos:null,sel:[],error:mensajeApi(e)});}
  }
  async function guardarCapacidades(){
    if(gestion?.tipo!=='capacidades'||!gestion.datos||lock.current)return;
    lock.current=true;ocupado(true);setError('');setAviso('');
    try{
      const datos=await configurarCapacidadesUsuario(gestion.usuario.id,gestion.sel);if(!mounted.current)return;
      setGestion(null);setAviso(`Permisos adicionales de ${gestion.usuario.username} actualizados (${asignadas(datos).length} asignados).`);
    }catch(e){if(mounted.current)setGestion({...gestion,error:mensajeApi(e,'No se pudieron guardar los permisos adicionales.')});}
    finally{lock.current=false;if(mounted.current)ocupado(false);}
  }
  async function restablecer(){
    if(gestion?.tipo!=='clave'||gestion.resultado||lock.current)return;
    const item=gestion.usuario;lock.current=true;ocupado(true);setGestion({...gestion,error:''});setAviso('');
    try{
      const resultado=await restablecerClaveUsuario(item.id);if(!mounted.current)return;
      setGestion({tipo:'clave',usuario:item,resultado,error:''});recargar();
    }catch(e){if(mounted.current)setGestion({...gestion,error:mensajeApi(e,'No se pudo restablecer la contraseña.')});}
    finally{lock.current=false;if(mounted.current)ocupado(false);}
  }
  function cerrarGestion(){if(!busy){setGestion(null);}}
  const sujeto=(u:Usuario)=>`${u.nombre} · ${u.username} · Rol actual: ${roles[u.rol]||u.rol}`;
  const sucio=gestion?.tipo==='rol'?gestion.rol!==gestion.usuario.rol||gestion.rol==='PROVEEDOR'&&gestion.proveedorId!==gestion.usuario.proveedor_id
    :gestion?.tipo==='capacidades'?!!gestion.datos&&!mismas(gestion.sel,asignadas(gestion.datos)):false;

  return <section className="usuarios-admin">
    {dialog}<ErpPageHeader level={2} title="Usuarios de tu organización" description="Cuentas personales, roles, permisos adicionales y contraseñas. Solo ves y gestionas las cuentas de tu organización." actions={<><button type="button" className="erp-button" disabled={busy||cargando} onClick={recargar}>Actualizar usuarios</button><button type="button" className="erp-button erp-button-primary" disabled={busy} onClick={()=>{setMostrar(value=>!value);setGestion(null);setError('');setFormVersion(v=>v+1);setRol('CONSULTA');setAreaId(null);setAreaQuery('');}}>{mostrar?'Cerrar alta de usuario':'Nuevo usuario'}</button></>}/>
    {error&&<div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="Revisa la cuenta" description={error}/></div>}
    {aviso&&<p className="usuarios-toast" role="status"><b aria-hidden="true">✓</b><span>{aviso}</span><button type="button" className="erp-button" aria-label="Cerrar aviso" onClick={()=>setAviso('')}>×</button></p>}
    {gestion?.tipo==='rol'&&<ErpTaskDialog title="Cambiar rol" description={sujeto(gestion.usuario)} busy={busy} dirty={sucio} onClose={cerrarGestion}
      discardDescription="El nuevo rol seleccionado no se guardará. La cuenta conserva su rol actual.">
      {enModal.dialog||<div className="usuarios-modal">
        <p>El rol define compras, inventarios, proveedores, entregas y requerimientos. Los almacenes y obras se asignan aparte. Al cambiarlo se cierran sus sesiones abiertas.</p>
        {gestion.error&&<ErpState kind="error" title="No se pudo cambiar el rol" description={gestion.error}/>}
        <fieldset disabled={busy} className="usuarios-modal-campos">
          <ErpField label="Nuevo rol" required><select value={gestion.rol} onChange={e=>setGestion({...gestion,rol:e.target.value as RolUsuario,proveedorId:null,error:''})}>{Object.entries(roles).map(([value,label])=><option value={value} key={value}>{label}</option>)}</select></ErpField>
          {gestion.rol==='PROVEEDOR'&&<ErpField label="Proveedor vinculado" required><select value={gestion.proveedorId??''} disabled={!proveedores.loaded||!!proveedores.error} onChange={e=>setGestion({...gestion,proveedorId:Number(e.target.value)||null,error:''})}><option value="">Selecciona un proveedor</option>{proveedores.items.map(p=><option key={p.id} value={p.id}>{p.razon_social}</option>)}</select></ErpField>}
        </fieldset>
        <div className="usuarios-modal-acciones"><button type="button" className="erp-button" disabled={busy} onClick={cerrarGestion}>Cancelar</button><button type="button" className="erp-button erp-button-primary" disabled={busy||!sucio} onClick={()=>void guardarRol()}>Revisar cambio de rol</button></div>
      </div>}
    </ErpTaskDialog>}
    {gestion?.tipo==='capacidades'&&<ErpTaskDialog title="Permisos adicionales" description={sujeto(gestion.usuario)} busy={busy} dirty={sucio} onClose={cerrarGestion}
      discardDescription="Los cambios de permisos sin guardar se descartarán. La cuenta conserva sus permisos actuales.">
      <div className="usuarios-modal">
        <p>Se suman a su rol. Solo puedes conceder o retirar los que tú mismo tienes. La configuración SUNAT (credenciales y certificados) es exclusiva de los administradores.</p>
        {gestion.error&&<ErpState kind="error" title={gestion.datos?'No se guardaron los cambios':'No se pudieron consultar sus permisos'} description={gestion.error}/>}
        {!gestion.datos?!gestion.error&&<ErpState kind="loading" title="Cargando permisos…"/>:<>
          {!gestion.datos.editable&&<p>El rol {roles[gestion.datos.rol]||gestion.datos.rol} no admite permisos adicionales.</p>}
          <fieldset disabled={busy||!gestion.datos.editable} className="usuarios-capacidades"><legend>Permisos que puedes conceder o retirar</legend>
            {gestion.datos.capacidades.map(c=><label key={c.codigo} data-bloqueada={!c.puedes_delegar||undefined}><input type="checkbox" name={c.codigo} checked={gestion.sel.includes(c.codigo)} disabled={!c.puedes_delegar}
              onChange={e=>setGestion({...gestion,error:'',sel:e.target.checked?[...gestion.sel,c.codigo]:gestion.sel.filter(x=>x!==c.codigo)})}/>
              <span>{c.descripcion}<small>{c.codigo}{!c.puedes_delegar?' · no puedes delegarlo porque tú no lo tienes':''}</small></span></label>)}</fieldset>
          <div className="usuarios-modal-acciones"><button type="button" className="erp-button" disabled={busy} onClick={cerrarGestion}>Cancelar</button><button type="button" className="erp-button erp-button-primary" disabled={busy||!gestion.datos.editable||!sucio} onClick={()=>void guardarCapacidades()}>{busy?'Guardando…':'Guardar cambios'}</button></div>
        </>}
      </div>
    </ErpTaskDialog>}
    {gestion?.tipo==='clave'&&<ErpTaskDialog title={gestion.resultado?`Contraseña temporal de ${gestion.resultado.username}`:'Restablecer contraseña'} description={sujeto(gestion.usuario)} busy={busy} dirty={false} onClose={cerrarGestion}>
      <div className="usuarios-modal">{gestion.resultado?<section className="usuarios-clave-temporal" aria-live="polite">
          <p><code data-clave-temporal>{gestion.resultado.clave_temporal}</code></p><p>{gestion.resultado.aviso} Entrégala por un canal seguro; no se vuelve a mostrar.</p>
          <div className="usuarios-modal-acciones"><button type="button" className="erp-button" onClick={()=>{void navigator.clipboard?.writeText(gestion.resultado?.clave_temporal??'').then(()=>setAviso('Contraseña temporal copiada al portapapeles.'),()=>undefined);}}>Copiar</button><button type="button" className="erp-button erp-button-primary" onClick={()=>setGestion(null)}>Ya la entregué, ocultar</button></div>
        </section>:<>
          <p>Se genera una contraseña temporal que verás una sola vez. Su contraseña actual deja de valer, sus sesiones abiertas se cierran y deberá elegir una nueva al ingresar. La temporal vence en 24 horas y sirve para un solo ingreso.</p>
          {gestion.error&&<ErpState kind="error" title="No se pudo restablecer" description={gestion.error}/>}
          <div className="usuarios-modal-acciones"><button type="button" className="erp-button" disabled={busy} onClick={cerrarGestion}>Cancelar</button><button type="button" className="erp-button erp-button-primary erp-button-danger" disabled={busy} onClick={()=>void restablecer()}>{busy?'Restableciendo…':'Restablecer contraseña'}</button></div>
        </>}</div>
    </ErpTaskDialog>}
    {mostrar&&<form key={formVersion} className="usuarios-alta" onSubmit={registrar}><ErpFormSection title="Crear usuario" description="Una cuenta por persona de tu organización; no compartas contraseñas."><fieldset disabled={busy}>
      <ErpField label="Nombre completo" required><input required name="nombre" minLength={2} maxLength={150} autoComplete="name"/></ErpField>
      <ErpField label="Nombre de usuario" required hint="Entre 3 y 50 caracteres, sin espacios."><input required name="username" minLength={3} maxLength={50} pattern="[^\s]+" autoComplete="off"/></ErpField>
      <ErpField label="Correo electrónico"><input type="email" name="email" maxLength={150} autoComplete="email"/></ErpField>
      <ErpField label="Contraseña inicial" required hint="Entre 8 y 128 caracteres."><input required name="password" type="password" minLength={8} maxLength={128} autoComplete="new-password"/></ErpField>
      <label className="usuarios-exigir"><input type="checkbox" name="exigir" defaultChecked/> Exigir que la cambie en su primer ingreso</label>
      <ErpField label="Rol de la cuenta" required><select required name="rol" value={rol} onChange={e=>setRol(e.target.value as RolUsuario)}>{Object.entries(roles).map(([value,label])=><option value={value} key={value}>{label}</option>)}</select></ErpField>
      <CompraCombobox label="Área organizacional" required value={areaQuery} loading={!areas.loaded} error={areas.error||undefined} placeholder="Buscar área por nombre o código"
        onChange={value=>{setAreaQuery(value);setAreaId(null);}}
        options={areas.items.filter(a=>`${a.nombre} ${a.codigo}`.toLocaleLowerCase('es').includes(areaQuery.toLocaleLowerCase('es'))).map(a=>({id:a.id,label:a.nombre,detail:a.codigo}))}
        onSelect={id=>{setAreaId(id);setAreaQuery(areas.items.find(a=>a.id===id)?.nombre||'');}} />
      {rol==='PROVEEDOR'&&<ErpField label="Proveedor vinculado" required><select name="proveedor" required disabled={!proveedores.loaded||!!proveedores.error}><option value="">Selecciona un proveedor</option>{proveedores.items.map(p=><option key={p.id} value={p.id}>{p.razon_social}</option>)}</select></ErpField>}
    </fieldset>{areas.error&&<ErpState kind="error" title="Áreas no disponibles" description="No se pudo consultar el catálogo autorizado. Reintenta o solicita acceso al responsable de usuarios." onRetry={()=>{setAreas({items:[],loaded:false,error:''});setAreaId(null);setAreaVersion(v=>v+1);}}/>}{areas.loaded&&!areas.error&&!areas.items.length&&<ErpState kind="empty" title="Sin áreas activas disponibles" description="El responsable de tu organización debe preparar un área organizacional antes de crear cuentas."/>}{rol==='PROVEEDOR'&&proveedores.error&&<ErpState kind="error" title="Proveedores no disponibles" description={proveedores.error} onRetry={()=>setProveedorVersion(v=>v+1)}/>}<ErpFormActions><button type="submit" className="erp-button erp-button-primary" disabled={busy||!areas.loaded||!!areas.error||!areas.items.length}>Revisar alta de usuario</button></ErpFormActions></ErpFormSection></form>}
    {cargando&&lista.length===0?<ErpState kind="loading" title="Cargando usuarios…"/>:errorListado?<ErpState kind="error" title="No se pudo actualizar usuarios" description={errorListado} onRetry={recargar}/>:<div className="erp-card"><ErpDataTable rows={lista} rowKey={u=>u.id} caption="Usuarios de la organización" searchText={u=>`${u.nombre} ${u.username} ${u.rol} ${u.email||''}`} searchLabel="Buscar usuarios" columns={[
      {key:'nombre',label:'Nombre / usuario',value:u=>u.nombre,render:u=><><strong>{u.nombre}</strong><small>{u.username} · ID {u.id}</small><small>{u.email||'Sin correo'}</small></>},
      {key:'rol',label:'Rol',value:u=>u.rol,render:u=><>{roles[u.rol]||u.rol}<small>{u.rol} · ID {u.rol_id??'Sin referencia'}</small></>},
      {key:'area',label:'Área organizacional',render:u=>u.area_organizacional_id===null?'Sin área asignada':`#${u.area_organizacional_id}`},
      {key:'proveedor',label:'Proveedor',render:u=>u.proveedor_id===null?'No aplica':`#${u.proveedor_id}`},
      {key:'estado',label:'Estado',value:u=>u.activo?1:0,render:u=><><ErpStatusBadge tone={u.activo?'success':'neutral'}>{u.activo?'Activo':'Inactivo'}</ErpStatusBadge>{u.debe_cambiar_clave&&<small>Cambio de contraseña pendiente</small>}</>},
      {key:'acciones',label:'Acciones',render:u=>u.id===usuario?.id?<span>Tu sesión actual</span>:<div className="usuarios-acciones">
        <button type="button" className="erp-button" disabled={busy} onClick={()=>{setError('');setAviso('');setGestion({tipo:'rol',usuario:u,rol:u.rol,proveedorId:u.proveedor_id,error:''});}}>Cambiar rol</button>
        {u.rol!=='ADMIN'&&u.rol!=='PROVEEDOR'&&<button type="button" className="erp-button" disabled={busy} onClick={()=>void abrirCapacidades(u)}>Permisos adicionales</button>}
        <button type="button" className="erp-button" disabled={busy} onClick={()=>{setError('');setAviso('');setGestion({tipo:'clave',usuario:u,resultado:null,error:''});}}>Restablecer contraseña</button>
        <button type="button" className="erp-button" disabled={busy} onClick={()=>void estado(u)}>{u.activo?'Desactivar usuario':'Activar usuario'}</button></div>},
    ]}/></div>}
  </section>;
}
