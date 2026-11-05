import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { RolPermisos } from './RolPermisos';
import { listarRoles, detalleRol, crearRol, copiarRol, editarRol } from '../api/roles';
import type { CatalogoRoles, RolDefinicion } from '../api/roles';
import { mensajeApi } from '../api/client';
import { ErpPageHeader, ErpState, ErpStatusBadge } from '../components/erp/ErpFeedback';
import { ErpDataTable } from '../components/erp/ErpDataTable';
import { ErpTaskDialog } from '../components/erp/ErpTaskDialog';
import './RolesPage.css';

type Tarea = { modo: 'crear' | 'copiar' | 'editar'; rol?: RolDefinicion };
const origen = { LEGACY: 'Legacy', SISTEMA: 'Sistema', PERSONALIZADO: 'Personalizado' };

export function RolesPage() {
  const [catalogo, setCatalogo] = useState<CatalogoRoles | null>(null);
  const [loading, setLoading] = useState(true), [error, setError] = useState(''), [notice, setNotice] = useState('');
  const [tarea, setTarea] = useState<Tarea | null>(null);
  const navigate = useNavigate(), rolId = Number(useParams().rolId) || 0;
  const [detalle, setDetalle] = useState<RolDefinicion | null>(null);
  const request = useRef(0);
  const load = useCallback(async () => {
    const seq = ++request.current; setLoading(true); setError('');
    try { const data = await listarRoles(); if (seq === request.current) setCatalogo(data); }
    catch (failure) { if (seq === request.current) { setCatalogo(null); setError(mensajeApi(failure)); } }
    finally { if (seq === request.current) setLoading(false); }
  }, []);
  const cancel = useCallback(() => { request.current++; }, []);
  useEffect(() => { let active = true; queueMicrotask(() => { if (active) void load(); }); return () => { active = false; cancel(); }; }, [load, cancel]);
  // Deep link /administracion/roles/:rolId opens the role popup over the list.
  useEffect(() => {
    let active = true;
    if (!rolId) { queueMicrotask(() => { if (active) setDetalle(null); }); return () => { active = false; }; }
    detalleRol(rolId).then(rol => { if (active) setDetalle(rol); }).catch(failure => { if (active) { setError(mensajeApi(failure)); navigate('/administracion/roles', { replace: true }); } });
    return () => { active = false; };
  }, [rolId, navigate]);
  async function abrir(rol: RolDefinicion) {
    setError('');
    try { setTarea({ modo: 'editar', rol: await detalleRol(rol.id) }); }
    catch (failure) { setError(mensajeApi(failure)); }
  }
  return <div className="erp-page roles-page">
    <ErpPageHeader title="Roles y permisos" module="Administración" description="Definiciones de roles de tu empresa."
      actions={<><button className="erp-button" disabled={loading} onClick={() => void load()}>Actualizar</button>
        {catalogo?.puede_crear && <button className="erp-button erp-button-primary" disabled={loading} onClick={() => setTarea({ modo: 'crear' })}>Crear rol</button>}</>} />
    <Link className="erp-link-target" to="/administracion">Volver a Administración</Link>
    {notice && <p role="status">{notice}</p>}
    {error && <ErpState kind="error" title="No se pudo completar la consulta" description={error} onRetry={() => void load()} />}
    {loading ? <ErpState kind="loading" title="Cargando roles…" /> : catalogo && <section className="erp-card">
      <ErpDataTable rows={catalogo.roles} rowKey={r => r.id} caption="Roles de tu empresa" searchLabel="Buscar por nombre o código" searchText={r => `${r.nombre} ${r.codigo}`}
        emptyState={<ErpState kind="empty" title="Aún no hay roles" description="Crea una definición para comenzar." />}
        columns={[
          { key: 'nombre', label: 'Rol', value: r => r.nombre, render: r => <><strong>{r.nombre}</strong><small className="roles-code">{r.codigo}</small></> },
          { key: 'origen', label: 'Origen', value: r => r.origen, render: r => <ErpStatusBadge tone="neutral">{origen[r.origen]}</ErpStatusBadge> },
          { key: 'estado', label: 'Estado', value: r => Number(r.activo), render: r => <ErpStatusBadge tone={r.activo ? 'success' : 'neutral'}>{r.activo ? 'Activo' : 'Inactivo'}</ErpStatusBadge> },
          { key: 'acciones', label: 'Acciones', render: r => <div className="roles-actions">
            <button className="erp-button" aria-label={`Ver ${r.nombre}`} onClick={() => navigate(`/administracion/roles/${r.id}`)}>Ver</button>
            {catalogo.puede_crear && <button className="erp-button" aria-label={`Copiar definición de ${r.nombre}`} onClick={() => setTarea({ modo: 'copiar', rol: r })}>Copiar</button>}
            {catalogo.puede_editar && r.origen === 'PERSONALIZADO' && <button className="erp-button" aria-label={`Editar ${r.nombre}`} onClick={() => void abrir(r)}>Editar</button>}
          </div> },
        ]} />
    </section>}
    {detalle && detalle.id === rolId && <RolDetalleDialog key={detalle.id} rol={detalle} onClose={() => navigate('/administracion/roles')} />}
    {tarea && <RolDialog key={`${tarea.modo}-${tarea.rol?.id ?? 'nuevo'}`} tarea={tarea} onClose={() => setTarea(null)} onSaved={() => {
      setTarea(null); setNotice('Definición de rol guardada correctamente.'); void load();
    }} />}
  </div>;
}

function RolDetalleDialog({ rol, onClose }: { rol: RolDefinicion; onClose: () => void }) {
  const [dirty, setDirty] = useState(false), [busy, setBusy] = useState(false);
  const shell = useRef<HTMLDivElement>(null);
  const onReadonly = useCallback(() => undefined, []);
  // The footer "Cerrar" reuses the dialog close path so the unsaved-changes confirmation always applies.
  const requestClose = () => shell.current?.closest('dialog')?.querySelector<HTMLButtonElement>('[aria-label="Cerrar ventana"]')?.click();
  return <ErpTaskDialog title={rol.nombre} wide description="Roles y permisos · Responsabilidades del rol" busy={busy} dirty={dirty} onClose={onClose}
    discardDescription="Los cambios de responsabilidades sin guardar se descartarán.">
    <div ref={shell} className="role-popup"><RolPermisos rol={rol} onDirty={setDirty} onBusy={setBusy} onReadonly={onReadonly} onClose={requestClose} /></div>
  </ErpTaskDialog>;
}

function RolDialog({ tarea, onClose, onSaved }: { tarea: Tarea; onClose: () => void; onSaved: () => void }) {
  const { modo, rol } = tarea;
  const [codigo, setCodigo] = useState(''), [nombre, setNombre] = useState(modo === 'crear' ? '' : rol?.nombre ?? '');
  const [motivo, setMotivo] = useState(''), [error, setError] = useState(''), [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const sending = useRef(false), summary = useRef<HTMLDivElement>(null);
  const dirty = !!codigo || !!motivo || nombre !== (modo === 'crear' ? '' : rol?.nombre ?? '');
  async function save(event: React.FormEvent) {
    event.preventDefault(); if (sending.current) return;
    const invalid: Record<string, string> = {};
    if (modo !== 'editar' && !/^[A-Za-z][A-Za-z0-9_-]{0,49}$/.test(codigo.trim())) invalid.codigo = 'Usa hasta 50 letras, números, guiones o guiones bajos; comienza por una letra.';
    if (!nombre.trim() || nombre.trim().length > 100) invalid.nombre = 'Escribe un nombre de hasta 100 caracteres.';
    if (!motivo.trim() || motivo.trim().length > 500) invalid.motivo = 'Indica el motivo de hasta 500 caracteres.';
    setErrors(invalid); setError('');
    if (Object.keys(invalid).length) { requestAnimationFrame(() => summary.current?.focus()); return; }
    sending.current = true; setBusy(true);
    try {
      const datos = { codigo: codigo.trim(), nombre: nombre.trim(), motivo: motivo.trim() };
      if (modo === 'editar' && rol) await editarRol(rol, datos.nombre, datos.motivo);
      else if (modo === 'copiar' && rol) await copiarRol(rol.id, datos);
      else await crearRol(datos);
      onSaved();
    } catch (failure) { setError(mensajeApi(failure)); requestAnimationFrame(() => summary.current?.focus()); }
    finally { sending.current = false; setBusy(false); }
  }
  const title = { crear: 'Crear rol', copiar: 'Copiar definición', editar: 'Editar rol' }[modo];
  return <ErpTaskDialog title={title} description={modo === 'editar' ? 'Actualiza el nombre de una definición personalizada.' : 'El nuevo rol se crea vacío, sin permisos ni usuarios.'}
    busy={busy} dirty={dirty} onClose={onClose} discardDescription="Los cambios sin guardar se descartarán.">
    <form noValidate onSubmit={event => void save(event)} className="roles-form">
      {(error || Object.keys(errors).length > 0) && <div ref={summary} role="alert" tabIndex={-1} className="roles-error">
        {error || 'Revisa los campos indicados.'}{Object.entries(errors).map(([key, value]) => <p key={key}><a href={`#rol-${key}`}>{value}</a></p>)}
      </div>}
      {modo !== 'editar' && <label htmlFor="rol-codigo">Código<input id="rol-codigo" value={codigo} maxLength={50} disabled={busy} aria-invalid={!!errors.codigo} aria-describedby={errors.codigo ? 'error-codigo' : undefined} onChange={e => setCodigo(e.target.value)} />{errors.codigo && <small id="error-codigo">{errors.codigo}</small>}</label>}
      <label htmlFor="rol-nombre">Nombre<input id="rol-nombre" value={nombre} maxLength={100} disabled={busy} aria-invalid={!!errors.nombre} aria-describedby={errors.nombre ? 'error-nombre' : undefined} onChange={e => setNombre(e.target.value)} />{errors.nombre && <small id="error-nombre">{errors.nombre}</small>}</label>
      <label htmlFor="rol-motivo">Motivo<textarea id="rol-motivo" value={motivo} maxLength={500} disabled={busy} aria-invalid={!!errors.motivo} aria-describedby={errors.motivo ? 'error-motivo' : undefined} onChange={e => setMotivo(e.target.value)} />{errors.motivo && <small id="error-motivo">{errors.motivo}</small>}</label>
      <div className="roles-actions"><button type="button" className="erp-button" disabled={busy} onClick={onClose}>Cancelar</button><button className="erp-button erp-button-primary" disabled={busy} type="submit">{busy ? 'Guardando…' : 'Guardar rol'}</button></div>
    </form>
  </ErpTaskDialog>;
}
