import { isAxiosError } from 'axios';
import { useEffect, useRef, useState } from 'react';
import { api, mensajeApi } from '../api/client';
import type { RolDefinicion } from '../api/roles';
import { ErpStatusBadge } from '../components/erp/ErpFeedback';
import { Search, ShieldCheck, LockKeyhole, ShieldAlert, ChevronDown } from 'lucide-react';
import { responsibilities, responsibilityAreas } from './roleResponsibilities';

type Capacidad = { codigo: string; nombre: string; modulo: string; delegable: boolean; activo: boolean; motivo_no_delegable: string };
type Configuracion = { rol_id: number; actualizado_en: string; solo_lectura: boolean; motivo_solo_lectura: string;
  asignadas: string[]; capacidades: Capacidad[]; alcance: { tipo: string; clave: string } };
type Responsabilidad = { id: string; area: string; proceso: string; nombre: string; descripcion: string; sensible: boolean; conjunta: boolean; concedible?: boolean; operaciones: readonly { codigo: string; nombre: string }[] };
const origen = { LEGACY: 'Legacy', SISTEMA: 'Sistema', PERSONALIZADO: 'Personalizado' };
const known = new Set<string>(responsibilities.flatMap(r => r.operaciones.map(o => o.codigo)));

// Responsibilities are a presentation grouping. Only a single-capability responsibility whose capability the API
// marks delegable can be toggled; multi-capability groups stay blocked until a joint-grant contract is approved.
export function RolPermisos({ rol, onDirty, onBusy, onReadonly, onClose }: { rol: RolDefinicion; onDirty: (value: boolean) => void; onBusy: (value: boolean) => void; onReadonly: (value: boolean) => void; onClose: () => void }) {
  const [data, setData] = useState<Configuracion | null>(null), [selected, setSelected] = useState<string[]>([]);
  const [tab, setTab] = useState<'general' | 'responsabilidades'>('general');
  const [area, setArea] = useState<string>(responsibilityAreas[0]), [proceso, setProceso] = useState('');
  const [query, setQuery] = useState(''), [motivo, setMotivo] = useState(''), [error, setError] = useState('');
  const [denegado, setDenegado] = useState(false);
  const [notice, setNotice] = useState(''), [busy, setBusy] = useState(false), [retry, setRetry] = useState(0);
  const sending = useRef(false), alert = useRef<HTMLParagraphElement>(null), content = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let active = true;
    void api.get<Configuracion>(`/api/v2/roles/${rol.id}/capacidades`).then(r => {
      if (active) { setData(r.data); setSelected(r.data.asignadas); setError(''); onReadonly(r.data.solo_lectura); }
    }).catch(e => { if (active) { setDenegado(isAxiosError(e) && e.response?.status === 403); setError(mensajeApi(e)); } });
    return () => { active = false; };
  }, [rol.id, retry, onReadonly]);
  const added = data ? selected.filter(c => !data.asignadas.includes(c)) : [], removed = data ? data.asignadas.filter(c => !selected.includes(c)) : [];
  const changes = added.length + removed.length;
  useEffect(() => { onDirty(changes > 0 || !!motivo); }, [changes, motivo, onDirty]);
  const legacy = rol.origen === 'LEGACY', readonly = data?.solo_lectura ?? true;
  const capability = new Map((data?.capacidades ?? []).map(c => [c.codigo, c]));
  // Any catalog code without a verified responsibility stays visible on its own instead of being dropped.
  const all: readonly Responsabilidad[] = [...responsibilities, ...(data?.capacidades ?? []).filter(c => !known.has(c.codigo)).map(c => ({
    id: `x-${c.codigo}`, area: 'Administración', proceso: 'Otras operaciones', nombre: c.nombre || 'Operación sin descripción', descripcion: 'Operación sin responsabilidad verificada.', sensible: true, conjunta: false, operaciones: [{ codigo: c.codigo, nombre: c.nombre || 'Operación' }] }))];
  const nameOf = (code: string) => all.flatMap(r => r.operaciones).find(o => o.codigo === code)?.nombre ?? 'Operación';
  const blocked = (r: Responsabilidad) => readonly ? '' : r.conjunta && !r.concedible ? 'Agrupa varias operaciones: su concesión conjunta requiere aprobación del propietario.' : r.operaciones.some(o => !capability.get(o.codigo)?.delegable) ? 'No delegable con la política vigente.' : '';
  const canToggle = (r: Responsabilidad) => !busy && !readonly && !blocked(r);
  function toggle(r: Responsabilidad) {
    if (!canToggle(r)) return;
    const codes = r.operaciones.map(o => o.codigo), on = codes.every(c => selected.includes(c));
    setSelected(current => on ? current.filter(c => !codes.includes(c)) : [...new Set([...current, ...codes])]); setNotice('');
  }
  function cancel() { if (data) setSelected(data.asignadas); setMotivo(''); setError(''); setNotice(''); }
  async function save(event: React.FormEvent) {
    event.preventDefault(); if (!data || sending.current || !changes) return;
    if (!motivo.trim()) { setError('Indica el motivo del cambio.'); requestAnimationFrame(() => alert.current?.focus()); return; }
    sending.current = true; setBusy(true); onBusy(true); setError(''); setNotice('');
    try {
      const response = await api.put<Configuracion>(`/api/v2/roles/${rol.id}/capacidades`, { codigos: selected, esperado_actualizado_en: data.actualizado_en, motivo: motivo.trim() });
      setData(response.data); setSelected(response.data.asignadas); setMotivo(''); onReadonly(response.data.solo_lectura);
      setNotice('Responsabilidades guardadas y confirmadas por el servidor.');
    } catch (failure) { setError(mensajeApi(failure)); requestAnimationFrame(() => alert.current?.focus()); }
    finally { sending.current = false; setBusy(false); onBusy(false); }
  }
  function tabKeys(event: React.KeyboardEvent<HTMLDivElement>) {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    const tabs = [...event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="tab"]:not(:disabled)')];
    const index = tabs.findIndex(button => button.getAttribute('aria-selected') === 'true');
    const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : (index + (event.key === 'ArrowLeft' ? -1 : 1) + tabs.length) % tabs.length;
    tabs[next]?.click(); tabs[next]?.focus();
  }
  function pickArea(name: string) { setArea(name); setProceso(''); content.current?.scrollTo({ top: 0 }); }
  const needle = query.trim().toLocaleLowerCase('es');
  const inArea = all.filter(r => r.area === area), procesos = [...new Set(inArea.map(r => r.proceso))];
  const activeProceso = procesos.includes(proceso) ? proceso : procesos[0] ?? '';
  const shown = needle ? all.filter(r => `${r.nombre} ${r.descripcion} ${r.proceso} ${r.area} ${r.operaciones.map(o => o.nombre).join(' ')}`.toLocaleLowerCase('es').includes(needle)) : inArea.filter(r => r.proceso === activeProceso);
  const count = (list: readonly Responsabilidad[]) => list.filter(r => r.operaciones.some(o => selected.includes(o.codigo))).length;
  const card = (r: Responsabilidad) => {
    const codes = r.operaciones.map(o => o.codigo), on = codes.filter(c => selected.includes(c)).length, was = codes.filter(c => data?.asignadas.includes(c)).length;
    const state = on === codes.length ? 'Asignada' : on ? `Parcial · ${on} de ${codes.length}` : 'No asignada';
    const pending = codes.some(c => selected.includes(c) !== !!data?.asignadas.includes(c)), reason = blocked(r);
    return <li key={r.id} className="resp-item" data-on={on === codes.length && on > 0} data-sensitive={r.sensible}>
      <div className="resp-main">
        <input type="checkbox" id={`resp-${r.id}`} data-responsibility={r.id} checked={on === codes.length} ref={el => { if (el) el.indeterminate = on > 0 && on < codes.length; }}
          disabled={!canToggle(r)} aria-describedby={`resp-${r.id}-desc`} onChange={() => toggle(r)} />
        <div className="resp-copy">
          <label htmlFor={`resp-${r.id}`}>{r.nombre}{needle && <small className="resp-where">{r.area} · {r.proceso}</small>}</label>
          <p id={`resp-${r.id}-desc`}>{r.descripcion}{reason && <span className="resp-blocked"><LockKeyhole size={12} aria-hidden="true" />{reason}</span>}</p>
        </div>
        <div className="resp-state">
          {r.sensible && <span className="resp-pill resp-pill-sensitive"><ShieldAlert size={12} aria-hidden="true" />Sensible</span>}
          <span className={`resp-pill ${pending ? 'resp-pill-pending' : on ? 'resp-pill-on' : ''}`}>{pending ? (on > was ? 'Por asignar' : 'Por retirar') : state}</span>
        </div>
      </div>
      {codes.length > 1 && <details className="resp-includes"><summary><ChevronDown size={14} aria-hidden="true" />Qué incluye ({codes.length})</summary>
        <ul>{r.operaciones.map(o => <li key={o.codigo}><span>{o.nombre}</span><span className={selected.includes(o.codigo) ? 'resp-op-on' : 'resp-op-off'}>{selected.includes(o.codigo) ? 'Asignada' : 'No asignada'}</span></li>)}</ul>
      </details>}
    </li>;
  };
  const header = <div className="role-detail-meta"><code>{rol.codigo}</code><span className="role-badge">{origen[rol.origen]}</span><ErpStatusBadge tone={rol.activo ? 'success' : 'neutral'}>{rol.activo ? 'Activo' : 'Inactivo'}</ErpStatusBadge>
    <span className="role-badge role-mode-badge">{!data ? denegado ? 'Definición del rol' : error ? 'Acceso sin verificar' : 'Verificando acceso' : readonly ? <><LockKeyhole size={12} aria-hidden="true" />&nbsp;Solo lectura</> : <><ShieldCheck size={12} aria-hidden="true" />&nbsp;Editable</>}</span></div>;
  return <form className="role-detail-shell" onSubmit={event => void save(event)}>
    {header}
    <div className="role-detail-tabs" role="tablist" aria-label="Secciones del rol" onKeyDown={tabKeys}>
      <button type="button" role="tab" id="role-tab-general" aria-controls="role-panel" aria-selected={tab === 'general'} tabIndex={tab === 'general' ? 0 : -1} onClick={() => setTab('general')}>General</button>
      <button type="button" role="tab" id="role-tab-responsabilidades" disabled={denegado || (!data && !error)} aria-controls="role-panel" aria-selected={tab === 'responsabilidades'} tabIndex={tab === 'responsabilidades' ? 0 : -1} onClick={() => setTab('responsabilidades')}>Responsabilidades</button>
    </div>
    <div ref={content} id="role-panel" className="roles-permissions-content" role="tabpanel" aria-labelledby={`role-tab-${tab}`} tabIndex={0}>
      {denegado && <p role="status">Puedes consultar la definición de este rol. Para ver sus responsabilidades, solicita autorización al responsable de accesos de tu empresa.</p>}
      {tab === 'general' ? <dl className="roles-detail">
        <div><dt>Nombre del rol</dt><dd>{rol.nombre}</dd></div><div><dt>Código</dt><dd><code>{rol.codigo}</code></dd></div>
        <div><dt>Origen</dt><dd>{origen[rol.origen]}</dd></div><div><dt>Estado</dt><dd><ErpStatusBadge tone={rol.activo ? 'success' : 'neutral'}>{rol.activo ? 'Activo' : 'Inactivo'}</ErpStatusBadge></dd></div>
        <div><dt>Última actualización</dt><dd>{new Date(rol.actualizado_en).toLocaleString('es-PE')}</dd></div>
      </dl> : !data ? (error ? <div className="roles-error" role="alert">{error} <button type="button" className="erp-button" onClick={() => setRetry(n => n + 1)}>Reintentar</button></div> : <p role="status">Cargando responsabilidades…</p>) : <>
        {(readonly || legacy) && <aside className="roles-readonly" aria-label="Permisos en solo lectura"><LockKeyhole size={18} aria-hidden="true" /><div>
          {readonly && <><strong>Solo lectura</strong><p>{data.solo_lectura ? data.motivo_solo_lectura : ''}</p></>}
          {legacy && <p>Rol legacy protegido: sus usuarios pueden tener acceso por vías distintas de las responsabilidades asociadas aquí.</p>}</div></aside>}
        <div className="resp-toolbar">
          <label className="roles-permission-search" htmlFor="resp-search"><span className="resp-sr">Buscar responsabilidades</span><div><Search size={18} aria-hidden="true" /><input id="resp-search" type="search" placeholder="Buscar responsabilidad…" value={query} onChange={e => setQuery(e.target.value)} /></div></label>
          <p className="resp-summary">{data.asignadas.length} {data.asignadas.length === 1 ? 'operación asociada' : 'operaciones asociadas'} directamente · no equivale al acceso efectivo de cada usuario</p>
        </div>
        {!needle && <div className="resp-areas" role="group" aria-label="Área funcional">{responsibilityAreas.map(a => <button key={a} type="button" aria-pressed={a === area} data-area={a} onClick={() => pickArea(a)}>{a}<span>{count(all.filter(r => r.area === a))}</span></button>)}</div>}
        {notice && <p className="resp-notice" role="status">{notice}</p>}
        {error && <p ref={alert} className="roles-error" role="alert" tabIndex={-1}>{error} {error === 'Indica el motivo del cambio.' ? <a href="#cap-motivo">Completar motivo</a> : 'Tus cambios siguen disponibles.'}</p>}
        {needle ? <section aria-label="Resultados de búsqueda" className="resp-results">{shown.length ? <ul className="resp-list">{shown.map(card)}</ul> : <p className="roles-permission-empty">No hay responsabilidades que coincidan.</p>}</section> :
        <div className="resp-layout">
          <nav className="resp-processes" aria-label={`Procesos de ${area}`}>
            <label className="resp-process-select" htmlFor="resp-process">Proceso<select id="resp-process" value={activeProceso} onChange={e => setProceso(e.target.value)}>{procesos.map(p => <option key={p}>{p}</option>)}</select></label>
            <ul>{procesos.map(p => { const list = inArea.filter(r => r.proceso === p); return <li key={p}><button type="button" data-process={p} aria-current={p === activeProceso ? 'true' : undefined} onClick={() => setProceso(p)}><span>{p}</span><small>{count(list)}/{list.length}</small></button></li>; })}</ul>
          </nav>
          <section className="resp-panel" aria-labelledby="resp-title"><h3 id="resp-title">{activeProceso}</h3><ul className="resp-list">{shown.map(card)}</ul></section>
        </div>}
      </>}
    </div>
    <footer className="role-detail-footer">
      {data && !readonly && (changes > 0 || motivo) ? <div className="resp-savebar">
        <details className="resp-review"><summary>{changes} {changes === 1 ? 'cambio pendiente' : 'cambios pendientes'} · revisar</summary><ul>
          {added.map(c => <li key={c}><span className="resp-pill resp-pill-pending">Agregar</span>{nameOf(c)}</li>)}{removed.map(c => <li key={c}><span className="resp-pill resp-pill-remove">Retirar</span>{nameOf(c)}</li>)}</ul></details>
        <label htmlFor="cap-motivo" className="resp-reason"><span>Motivo del cambio</span><input id="cap-motivo" value={motivo} maxLength={500} disabled={busy} placeholder="Obligatorio para guardar" aria-invalid={error === 'Indica el motivo del cambio.'} onChange={e => setMotivo(e.target.value)} /></label>
      </div> : <span className="role-footer-status" role="status">{!data ? '' : readonly ? 'Consulta de responsabilidades' : 'Sin cambios pendientes'}</span>}
      <div className="roles-actions">{data && !readonly && <><button className="erp-button" type="button" disabled={busy || !changes && !motivo} onClick={cancel}>Cancelar</button><button className="erp-button erp-button-primary" type="submit" disabled={busy || !changes}>{busy ? 'Guardando…' : 'Guardar cambios'}</button></>}<button className="erp-button" type="button" disabled={busy} onClick={onClose}>Cerrar</button></div>
    </footer>
  </form>;
}
