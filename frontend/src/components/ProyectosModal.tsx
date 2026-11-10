import { useEffect, useId, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import type { Dispatch, FormEvent, KeyboardEvent, ReactNode, SetStateAction } from 'react';
import { cambiarEstadoProyecto, crearProyecto, editarNombreProyecto, listarProyectos } from '../api/proyectos';
import { guardarRecepcionProyecto } from '../api/maestrosGre';
import { CLASIFICACION_TEXTO } from '../api/greSimulada';
import type { CapacidadesProyectos } from '../api/proyectos';
import { mensajeApi } from '../api/client';
import { listarEmpresas } from '../api/empresasGestionadas';
import type { EmpresaGestionada } from '../api/empresasGestionadas';
import type { Proyecto, TipoProyecto } from '../types/proyecto';
import { IconActualizar, IconAgregar, IconCerrar, IconEditar, IconExito } from '../ui/iconBank';
import { ErpField, ErpFormActions } from './erp/ErpForm';
import { UbigeoSelector } from './UbigeoSelector';
import { textoUbicacion } from '../api/ubigeo';
import { ErpState, ErpStatusBadge } from './erp/ErpFeedback';
import { useErpConfirmation } from './erp/useErpConfirmation';
import { useCapacidadesProyectos } from '../hooks/useCapacidadesProyectos';
import './ProyectosModal.css';

interface Props { abierto: boolean; onCerrar: () => void; onCambio?: (proyecto?: Proyecto) => void | Promise<void> }
interface Edicion { tipo: 'crear' | 'editar'; proyecto?: Proyecto; nombre: string; empresa: string; clasificacion: TipoProyecto; padre: string; desdePadre?: boolean; organizar?: boolean; direccion: string; ubigeo: string | null; establecimiento?: string; condicion?: string; punto?: string }
interface Validacion { nombre?: string; empresa?: string; padre?: string; ubicacion?: string; establecimiento?: string }
const tiposProyecto: TipoProyecto[] = ['PROYECTO', 'TORRE', 'FRENTE', 'ETAPA'];
export function ProyectosModal(props: Props) { return props.abierto ? <GestorProyectos {...props} /> : null; }
export function ProyectosGestion() { return <GestorProyectos abierto onCerrar={() => {}} pagina />; }

function JerarquiaProyectos({ proyectos, empresaNombre, acciones, contraidos, setContraidos, seleccionado }: { proyectos: Proyecto[]; empresaNombre: (p: Proyecto) => string; acciones: (p: Proyecto) => ReactNode; contraidos: Set<number>; setContraidos: Dispatch<SetStateAction<Set<number>>>; seleccionado?: number }) {
  const treeId = useId();
  const fila = (p: Proyecto, hijos = 0) => <div className={'proyectos-tree-row' + (seleccionado === p.id ? ' proyectos-tree-selected' : '')}>
    <div className="proyectos-tree-name">
      {hijos > 0 ? <button type="button" className="proyectos-tree-toggle" aria-label={(contraidos.has(p.id) ? 'Expandir ' : 'Contraer ') + p.nombre}
        aria-expanded={!contraidos.has(p.id)} aria-controls={treeId + '-' + p.id} onClick={() => setContraidos(actual => { const next = new Set(actual); if (next.has(p.id)) next.delete(p.id); else next.add(p.id); return next; })}>
        <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d={contraidos.has(p.id) ? 'm6 3 5 5-5 5' : 'm3 6 5 5 5-5'} stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" /></svg>
      </button> : <span className="proyectos-tree-spacer" aria-hidden="true" />}
      <div className="proyectos-nombre"><strong>{p.nombre}</strong><small>#{p.id}{hijos > 0 && <span className="proyectos-tree-count"> · {hijos} {hijos === 1 ? 'subproyecto' : 'subproyectos'}</span>}</small></div>
    </div>
    <span className={'proyectos-type-chip proyectos-type-' + (p.tipo ?? 'PROYECTO').toLowerCase()}>{p.tipo ?? 'PROYECTO'}</span>
    <div className="proyectos-tree-meta"><span className="proyectos-empresa-nombre">{empresaNombre(p)}</span>
      <span className="proyectos-tree-status"><ErpStatusBadge tone={p.estado === 'ACTIVO' ? 'success' : 'neutral'}>{p.estado}</ErpStatusBadge></span></div>
    <div className="proyectos-tree-actions">{acciones(p)}</div>
  </div>;
  const principales = proyectos.filter(p => !p.padre_id);
  const sinPrincipal = proyectos.filter(p => p.padre_id && !proyectos.some(principal => principal.id === p.padre_id));
  return <div className="proyectos-hierarchy" aria-label="Jerarquía de proyectos disponibles">
    <div className="proyectos-tree-head" aria-hidden="true"><span>Proyecto u obra</span><span>Tipo</span><span>Empresa responsable</span><span>Estado</span><span>Acciones</span></div>
    <ul className="proyectos-tree-roots">{principales.map(p => { const hijos = proyectos.filter(hijo => hijo.padre_id === p.id); return <li key={p.id}>
      {fila(p, hijos.length)}
      {hijos.length > 0 && <ul id={treeId + '-' + p.id} className="proyectos-tree-children" hidden={contraidos.has(p.id)} aria-label={'Subproyectos de ' + p.nombre}>{hijos.map(hijo => <li key={hijo.id} className="proyectos-tree-child">{fila(hijo)}</li>)}</ul>}
    </li>; })}</ul>
    {sinPrincipal.length > 0 && <section className="proyectos-tree-unlinked" aria-label="Subproyectos sin principal en esta vista"><p className="proyectos-form-hint">El principal de estos subproyectos está fuera de los filtros o de tu acceso.</p><ul>{sinPrincipal.map(p => <li key={p.id} className="proyectos-tree-child">{fila(p)}</li>)}</ul></section>}
  </div>;
}

/** Local menu; portal escapes catalogue overflow. */
function AccionesProyecto({ proyecto, capacidades, busy, editar, organizar, estado, agregar }: {
  proyecto: Proyecto; capacidades: CapacidadesProyectos; busy: boolean; editar: () => void; organizar: () => void; estado: () => void; agregar?: () => void;
}) {
  const [position, setPosition] = useState<{ top: number; left: number; host: HTMLElement } | null>(null);
  const trigger = useRef<HTMLButtonElement>(null), menu = useRef<HTMLDivElement>(null), last = useRef(false);
  const menuId = useId();
  const close = (focus = false) => { setPosition(null); if (focus) trigger.current?.focus({ preventScroll: true }); };
  useEffect(() => {
    if (!position) return;
    const items = menu.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]');
    items?.[last.current ? items.length - 1 : 0]?.focus();
    const outside = (event: PointerEvent) => {
      if (!menu.current?.contains(event.target as Node) && !trigger.current?.contains(event.target as Node)) setPosition(null);
    };
    const dismiss = () => {
      if (menu.current?.contains(document.activeElement)) trigger.current?.focus({ preventScroll: true });
      setPosition(null);
    };
    document.addEventListener('pointerdown', outside); window.addEventListener('resize', dismiss); window.addEventListener('scroll', dismiss, true);
    return () => { document.removeEventListener('pointerdown', outside); window.removeEventListener('resize', dismiss); window.removeEventListener('scroll', dismiss, true); };
  }, [position]);
  function open(fromEnd = false) {
    const rect = trigger.current?.getBoundingClientRect(); if (!rect) return;
    last.current = fromEnd;
    const height = 192;
    setPosition({ left: Math.max(8, Math.min(rect.right - 184, window.innerWidth - 192)), top: rect.bottom + height + 8 < window.innerHeight ? rect.bottom + 6 : Math.max(8, rect.top - height - 6), host: trigger.current?.closest('dialog') ?? document.body });
  }
  function keyboard(event: KeyboardEvent<HTMLDivElement>) {
    const items = Array.from(menu.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]') ?? []);
    const index = items.indexOf(document.activeElement as HTMLButtonElement);
    if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); close(true); }
    else if (event.key === 'Tab') close(true);
    else if (['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) {
      event.preventDefault();
      const next = event.key === 'Home' ? 0 : event.key === 'End' ? items.length - 1 : (index + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
      items[next]?.focus();
    }
  }
  if (!capacidades.editar && !capacidades.cambiar_estado && !agregar) return null;
  return <div className="proyectos-row-actions">
    {capacidades.editar && <button type="button" className="erp-button proyectos-edit-button" disabled={busy} aria-label={'Editar proyecto ' + proyecto.nombre} onClick={editar}><IconEditar size={14} aria-hidden="true" />Editar</button>}
    <button ref={trigger} type="button" className="erp-button proyectos-more-button" disabled={busy} aria-label={'Acciones de ' + proyecto.nombre}
      aria-haspopup="menu" aria-expanded={!!position} aria-controls={position ? menuId : undefined}
      onClick={() => position ? close() : open()} onKeyDown={event => { if (event.key === 'ArrowDown' || event.key === 'ArrowUp') { event.preventDefault(); open(event.key === 'ArrowUp'); } }}><span aria-hidden="true">⋯</span></button>
    {position && createPortal(<div ref={menu} id={menuId} role="menu" aria-label={'Acciones de ' + proyecto.nombre} className="proyectos-action-menu" style={{ top: position.top, left: position.left }} onKeyDown={keyboard}>
      {capacidades.crear && agregar && <button type="button" role="menuitem" onClick={() => { close(true); agregar(); }}>Agregar torre o frente</button>}
      {capacidades.editar && <button type="button" role="menuitem" onClick={() => { close(true); editar(); }}>Editar</button>}
      {capacidades.editar && <button type="button" role="menuitem" onClick={() => { close(true); organizar(); }}>Organizar proyecto</button>}
      {capacidades.cambiar_estado && <button type="button" role="menuitem" className={proyecto.estado === 'ACTIVO' ? 'proyectos-menu-danger' : undefined} onClick={() => { close(true); estado(); }}>{proyecto.estado === 'ACTIVO' ? 'Desactivar' : 'Activar'}</button>}
    </div>, position.host)}
  </div>;
}

/** Nearest ancestor location along the confirmed parent chain (mirrors the backend resolver). */
function ubicacionHeredada(proyectos: Proyecto[], padreId: number): Proyecto | undefined {
  const vistos = new Set<number>(); let nodo = proyectos.find(p => p.id === padreId);
  while (nodo && !vistos.has(nodo.id)) { vistos.add(nodo.id); if (nodo.ubigeo) return nodo; nodo = proyectos.find(p => p.id === nodo?.padre_id); }
  return undefined;
}

function EditorProyecto({ datos, empresas, proyectos, busy, error, validacion, cambiar, seleccionar, cerrar, guardar }: {
  datos: Edicion; empresas: EmpresaGestionada[]; proyectos: Proyecto[]; busy: boolean; error: string; validacion: Validacion;
  cambiar: (data: Edicion) => void; seleccionar: (proyecto: Proyecto) => void; cerrar: () => void; guardar: (event: FormEvent<HTMLFormElement>) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null), nombre = useRef<HTMLInputElement>(null), empresa = useRef<HTMLSelectElement>(null), padreRef = useRef<HTMLSelectElement>(null), errorRef = useRef<HTMLDivElement>(null);
  const title = useId(), description = useId();
  useEffect(() => {
    const element = ref.current, opener = document.activeElement as HTMLElement | null;
    if (element && !element.open) { element.showModal(); if (nombre.current && !nombre.current.readOnly) nombre.current.focus(); else element.querySelector<HTMLSelectElement>('select')?.focus(); }
    return () => { if (element?.open) element.close(); if (opener?.isConnected) opener.focus(); };
  }, []);
  useEffect(() => {
    if (validacion.nombre) nombre.current?.focus(); else if (validacion.empresa) empresa.current?.focus(); else if (validacion.padre) padreRef.current?.focus(); else if (error) errorRef.current?.focus();
  }, [validacion, error]);
  return <dialog ref={ref} className="erp-dialog proyectos-editor" aria-labelledby={title} aria-describedby={description} aria-busy={busy}
    onKeyDown={event => { if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); if (!busy) cerrar(); } }}
    onCancel={event => { event.preventDefault(); if (!busy) cerrar(); }}>
    <header className="erp-dialog-header"><div><h2 id={title}>{datos.organizar ? 'Organizar proyecto' : datos.tipo === 'crear' ? 'Nuevo proyecto' : 'Editar proyecto'}</h2>
      <p id={description}>{datos.tipo === 'crear' ? 'Completa los datos de la nueva obra.' : 'Proyecto #' + datos.proyecto?.id + ' · Los cambios conservarán su historial.'}</p></div>
      <button type="button" className="erp-button proyectos-close-button" aria-label="Cerrar formulario de proyecto" disabled={busy} onClick={cerrar}><IconCerrar size={18} aria-hidden="true" /></button></header>
    <form onSubmit={guardar} noValidate><div className="erp-dialog-body">
      {error && <div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="No se pudo guardar el proyecto" description={error} /></div>}
      <fieldset disabled={busy}>
        {datos.organizar && <>
          <ErpField label="Proyecto seleccionado" required><select value={datos.proyecto?.id} onChange={event => { const elegido = proyectos.find(p => p.id === Number(event.target.value)); if (elegido) seleccionar(elegido); }}>
            <optgroup label="Principales independientes · revisión opcional">{proyectos.filter(p => !p.padre_id).map(p => <option key={p.id} value={p.id}>{p.nombre} · #{p.id}</option>)}</optgroup>
            <optgroup label="Subproyectos relacionados">{proyectos.filter(p => p.padre_id).map(p => <option key={p.id} value={p.id}>{p.nombre} · #{p.id}</option>)}</optgroup>
          </select></ErpField>
          <p className="proyectos-form-hint">Los proyectos independientes pueden ser válidos. Revisa cada relación y confirma individualmente; no se organizan registros automáticamente.</p>
        </>}
        <ErpField label="Nombre del proyecto" required error={validacion.nombre}><input ref={nombre} readOnly={datos.organizar} required minLength={2} maxLength={200} value={datos.nombre} autoComplete="off" onChange={event => cambiar({ ...datos, nombre: event.target.value })} /></ErpField>
        <ErpField label={datos.organizar ? 'Tipo de elemento' : 'Tipo'} required><select value={datos.clasificacion} onChange={event => cambiar({ ...datos, clasificacion: event.target.value as TipoProyecto, padre: event.target.value === 'PROYECTO' ? '' : datos.padre })}>
          {tiposProyecto.filter(tipo => !datos.desdePadre || tipo !== 'PROYECTO').map(tipo => <option key={tipo} value={tipo}>{tipo === 'PROYECTO' ? 'PROYECTO · Principal' : tipo}</option>)}
        </select></ErpField>
        <ErpField label="Empresa responsable" required={datos.tipo === 'crear'} error={validacion.empresa}><select ref={empresa} value={datos.empresa} disabled={datos.desdePadre || datos.organizar} onChange={event => cambiar({ ...datos, empresa: event.target.value, padre: '' })}>
          <option value="" disabled={!!datos.proyecto?.empresa_id}>{datos.tipo === 'crear' ? 'Selecciona una empresa' : 'Pendiente de asignar'}</option>
          {empresas.filter(e => e.activo || String(e.id) === datos.empresa).map(e => <option key={e.id} value={e.id} disabled={!e.activo}>{e.nombre}{!e.activo ? ' (inactiva)' : ''}</option>)}
        </select></ErpField>
        {datos.clasificacion !== 'PROYECTO' && <ErpField label="Proyecto principal" required error={validacion.padre}><select ref={padreRef} value={datos.padre} disabled={datos.desdePadre} onChange={event => cambiar({ ...datos, padre: event.target.value })}>
          <option value="">Selecciona un principal de la misma empresa</option>
          {proyectos.filter(p => p.id !== datos.proyecto?.id && (p.tipo ?? 'PROYECTO') === 'PROYECTO' && p.empresa_id === Number(datos.empresa) && (p.estado === 'ACTIVO' || String(p.id) === datos.padre)).map(p => <option key={p.id} value={p.id}>{p.nombre}{p.estado !== 'ACTIVO' ? ' (inactivo)' : ''}</option>)}
          {datos.padre && !proyectos.some(p => String(p.id) === datos.padre) && <option value={datos.padre} disabled>Principal no disponible para tu acceso</option>}
        </select></ErpField>}
        {datos.organizar && <section className="proyectos-organization-preview" aria-label="Vista previa de organización" aria-live="polite">
          <div><h3>Organización actual</h3><p>{datos.proyecto?.padre_id ? proyectos.find(p => p.id === datos.proyecto?.padre_id)?.nombre ?? 'Principal no disponible para tu acceso' : 'Sin proyecto principal'}</p><p>{datos.proyecto?.padre_id ? '└─ ' : ''}{datos.proyecto?.nombre} · {datos.proyecto?.tipo ?? 'PROYECTO'}</p></div>
          <div><h3>Nueva organización</h3><p>{datos.padre ? proyectos.find(p => String(p.id) === datos.padre)?.nombre ?? 'Principal no disponible para tu acceso' : datos.clasificacion === 'PROYECTO' ? 'Sin proyecto principal' : 'Selecciona un principal'}</p><p>{datos.padre ? '└─ ' : ''}{datos.nombre} · {datos.clasificacion}</p></div>
        </section>}
        {!datos.organizar && <section className="proyectos-ubicacion" aria-label="Ubicación de la obra"><h3>Ubicación de la obra</h3>
          <ErpField label="Dirección física" error={validacion.ubicacion} hint="Opcional. Se reutiliza en entregas y guías de remisión."><input maxLength={250} value={datos.direccion} onChange={event => cambiar({ ...datos, direccion: event.target.value })} /></ErpField>
          <UbigeoSelector value={datos.ubigeo} onChange={ubigeo => cambiar({ ...datos, ubigeo })} />
          {/* UAT-008: una obra de cliente o un punto operativo no es un establecimiento propio y no lleva código SUNAT. */}
          <ErpField label="Condición fiscal del lugar" hint="Solo un establecimiento fiscal propio lleva código SUNAT; la GRE lo exige únicamente entre establecimientos de la misma empresa (motivo 04).">
            <select className="erp-select" value={datos.condicion ?? ''} onChange={event => { const condicion = event.target.value; cambiar({ ...datos, condicion, establecimiento: condicion === 'ESTABLECIMIENTO_PROPIO' || (condicion === '' && datos.establecimiento) ? datos.establecimiento : '' }); }}>
              <option value="">Sin clasificar</option>{Object.entries(CLASIFICACION_TEXTO).map(([codigo, texto]) => <option key={codigo} value={codigo}>{texto}</option>)}</select></ErpField>
          {datos.ubigeo && (datos.condicion === 'ESTABLECIMIENTO_PROPIO' || (!datos.condicion && !!datos.establecimiento)) && <ErpField label="Código de establecimiento SUNAT" error={validacion.establecimiento} hint="Solo si esta dirección está registrada como establecimiento anexo en el RUC de la empresa (4 dígitos). Kardex no lo deduce ni usa 0000.">
            <input inputMode="numeric" pattern="[0-9]{4}" maxLength={4} value={datos.establecimiento ?? ''} onChange={event => cambiar({ ...datos, establecimiento: event.target.value.trim() })} /></ErpField>}
          <ErpField label="Punto de recepción interno" hint="Opcional: torre, frente, almacén de obra o espacio asignado. Dato operativo, no fiscal."><input maxLength={120} value={datos.punto ?? ''} onChange={event => cambiar({ ...datos, punto: event.target.value })} /></ErpField>
          {datos.clasificacion !== 'PROYECTO' && !datos.ubigeo && (() => { const heredada = ubicacionHeredada(proyectos, Number(datos.padre)); return <p className="proyectos-form-hint">{heredada ? `Sin ubicación propia se usará la del principal: ${heredada.direccion} (${textoUbicacion(heredada.ubicacion)}).` : 'Ni este elemento ni su principal tienen ubicación registrada.'}</p>; })()}
        </section>}
        {datos.desdePadre && <p className="proyectos-form-hint">La empresa se hereda del principal seleccionado. Puedes elegir TORRE, FRENTE o ETAPA.</p>}
        {datos.tipo === 'editar' && <p className="proyectos-form-hint">Para reorganizar, cambia el tipo o el principal. No se trasladan operaciones ni permisos. Una empresa con relaciones o historial operativo no puede cambiarse.</p>}
        {datos.tipo === 'crear' && <p className="proyectos-form-hint">El proyecto se creará en estado <ErpStatusBadge tone="success">ACTIVO</ErpStatusBadge>.</p>}
        {!empresas.some(e => e.activo) && <p className="proyectos-form-hint">Prepara el catálogo de empresas gestionadas para asignar nuevas obras.</p>}
      </fieldset></div>
      <footer className="erp-dialog-actions"><ErpFormActions><button type="button" className="erp-button" disabled={busy} onClick={cerrar}>Cancelar</button>
        <button type="submit" className="erp-button erp-button-primary" disabled={busy}>{busy ? 'Procesando…' : datos.organizar ? 'Revisar organización' : 'Revisar y guardar'}</button></ErpFormActions></footer>
    </form>
  </dialog>;
}

function GestorProyectos({ onCerrar, onCambio, pagina = false }: Props & { pagina?: boolean }) {
  const acceso = useCapacidadesProyectos(), capacidades = acceso.capacidades;
  const [lista, setLista] = useState<Proyecto[]>([]), [empresas, setEmpresas] = useState<EmpresaGestionada[]>([]);
  const [buscar, setBuscar] = useState(''), [estado, setEstado] = useState('ACTIVO'), [empresa, setEmpresa] = useState('');
  const [contraidos, setContraidos] = useState<Set<number>>(() => new Set()), [seleccionado, setSeleccionado] = useState<number>();
  const [version, setVersion] = useState(0), [carga, setCarga] = useState<{ capacidades: CapacidadesProyectos; version: number; error: string } | null>(null);
  const cargando = carga?.capacidades !== capacidades || carga?.version !== version;
  const errorListado = cargando ? '' : carga?.error;
  const [form, setForm] = useState<Edicion | null>(null), [validacion, setValidacion] = useState<Validacion>({});
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [formError, setFormError] = useState(''), [aviso, setAviso] = useState('');
  const modal = useRef<HTMLDialogElement>(null), cerrar = useRef<HTMLButtonElement>(null), lock = useRef(false), mounted = useRef(true), automatico = useRef(false);
  const title = useId(), { request, dialog } = useErpConfirmation();
  useEffect(() => {
    mounted.current = true; const element = modal.current;
    if (element && !element.open) { element.showModal(); cerrar.current?.focus(); }
    return () => { mounted.current = false; if (element?.open) element.close(); };
  }, []);
  useEffect(() => {
    let activo = true; if (!capacidades?.ver) return;
    void Promise.all([listarProyectos({ soloActivos: false }), listarEmpresas()]).then(([data, companies]) => {
      if (activo) { setLista(data); setEmpresas(companies); setCarga({ capacidades, version, error: '' }); }
    }).catch(e => { if (activo) setCarga({ capacidades, version, error: mensajeApi(e) }); });
    return () => { activo = false; };
  }, [version, capacidades]);
  useEffect(() => {
    if (!pagina && !automatico.current && capacidades?.crear && !cargando && !errorListado) {
      automatico.current = true; setForm({ tipo: 'crear', nombre: '', empresa: '', clasificacion: 'PROYECTO', padre: '', direccion: '', ubigeo: null });
    }
  }, [pagina, capacidades, cargando, errorListado]);
  function abrir(proyecto?: Proyecto, padre?: Proyecto, organizar = false) {
    if (lock.current) return;
    setForm({ tipo: proyecto ? 'editar' : 'crear', proyecto, nombre: proyecto?.nombre ?? '', empresa: String(padre?.empresa_id ?? proyecto?.empresa_id ?? ''), clasificacion: padre ? 'TORRE' : proyecto?.tipo ?? 'PROYECTO', padre: String(padre?.id ?? proyecto?.padre_id ?? ''), desdePadre: !!padre, organizar, direccion: proyecto?.direccion ?? '', ubigeo: proyecto?.ubigeo ?? null, establecimiento: proyecto?.codigo_establecimiento_sunat ?? '', condicion: proyecto?.clasificacion_ubicacion ?? '', punto: proyecto?.punto_recepcion ?? '' });
    setValidacion({}); setFormError(''); setError(''); setAviso('');
  }
  async function cerrarFormulario() {
    if (lock.current || !form) return false;
    const originalEmpresa = form.proyecto?.empresa_id ? String(form.proyecto.empresa_id) : '';
    if (form.nombre !== (form.proyecto?.nombre ?? '') || form.empresa !== originalEmpresa || form.clasificacion !== (form.proyecto?.tipo ?? 'PROYECTO') || form.padre !== String(form.proyecto?.padre_id ?? '') || form.direccion !== (form.proyecto?.direccion ?? '') || form.ubigeo !== (form.proyecto?.ubigeo ?? null) || (form.establecimiento ?? '') !== (form.proyecto?.codigo_establecimiento_sunat ?? '') || (form.condicion ?? '') !== (form.proyecto?.clasificacion_ubicacion ?? '') || (form.punto ?? '') !== (form.proyecto?.punto_recepcion ?? '')) {
      lock.current = true; setBusy(true);
      try {
        const acepta = await request({ title: 'Descartar cambios', confirmLabel: 'Descartar cambios', destructive: true, body: <p>Los datos ingresados todavía no se han guardado. Puedes volver al formulario para conservarlos.</p> });
        if (!acepta || !mounted.current) return false;
      } finally { lock.current = false; if (mounted.current) setBusy(false); }
    }
    setForm(null); setFormError(''); setValidacion({});
    return true;
  }
  async function elegirOrganizacion(proyecto: Proyecto) {
    if (lock.current) return;
    if (form && !await cerrarFormulario()) return;
    abrir(proyecto, undefined, true);
  }
  async function aplicar(tipo: 'crear' | 'editar' | 'estado', proyecto?: Proyecto) {
    if (lock.current || cargando) return;
    setError(''); setFormError(''); setAviso('');
    if (!(tipo === 'crear' ? capacidades?.crear : tipo === 'editar' ? capacidades?.editar : capacidades?.cambiar_estado)) {
      if (form) setFormError('No tienes permiso para realizar esta acción.'); else setError('No tienes permiso para realizar esta acción.');
      return;
    }
    const texto = (form?.nombre ?? '').trim().replace(/\s+/g, ' '), elegida = form?.empresa ?? '';
    if (tipo !== 'estado') {
      const errores: Validacion = {};
      if (texto.length < 2 || texto.length > 200) errores.nombre = 'Ingresa un nombre de entre 2 y 200 caracteres.';
      if ((tipo === 'crear' && !elegida) || (elegida && elegida !== String(proyecto?.empresa_id) && !empresas.some(e => e.activo && e.id === Number(elegida)))) errores.empresa = 'Selecciona una empresa responsable activa.';
      const relacionConservada = tipo === 'editar' && !!proyecto?.padre_id && form?.padre === String(proyecto.padre_id) && elegida === String(proyecto.empresa_id);
      if (form?.clasificacion !== 'PROYECTO' && !relacionConservada && !lista.some(p => String(p.id) === form?.padre && p.id !== proyecto?.id && (p.tipo ?? 'PROYECTO') === 'PROYECTO' && p.empresa_id === Number(elegida) && p.estado === 'ACTIVO')) errores.padre = 'Selecciona un proyecto principal válido de la misma empresa y disponible para tu acceso.';
      if (form && !form.organizar && (form.direccion.trim() !== '') !== (form.ubigeo !== null)) errores.ubicacion = 'Completa la dirección y el distrito, o deja ambos vacíos.';
      if (form && !form.organizar && form.establecimiento && (!/^[0-9]{4}$/.test(form.establecimiento) || form.ubigeo === null)) errores.establecimiento = form.ubigeo === null ? 'Registra primero la dirección y el distrito propios de esta ubicación.' : 'Escribe los 4 dígitos del código, o déjalo vacío.';
      setValidacion(errores);
      if (form && !form.organizar && form.establecimiento && form.condicion && form.condicion !== 'ESTABLECIMIENTO_PROPIO') errores.establecimiento = 'Solo un establecimiento fiscal propio lleva código SUNAT.';
      if (errores.nombre || errores.empresa || errores.padre || errores.ubicacion || errores.establecimiento) return;
      if (!form || (tipo === 'editar' && form.proyecto?.id !== proyecto?.id)) return;
    }
    const activar = proyecto?.estado !== 'ACTIVO';
    lock.current = true; setBusy(true);
    try {
      const acepta = await request({ title: form?.organizar && tipo === 'editar' ? 'Confirmar organización del proyecto' : tipo === 'crear' ? 'Crear proyecto' : tipo === 'editar' ? 'Guardar cambios del proyecto' : activar ? 'Activar proyecto' : 'Desactivar proyecto',
        confirmLabel: tipo === 'crear' ? 'Confirmar creación' : tipo === 'editar' ? 'Confirmar cambios' : activar ? 'Confirmar activación' : 'Confirmar desactivación', destructive: tipo === 'estado' && !activar,
        body: <><p><strong>{tipo === 'estado' ? proyecto?.nombre : texto}</strong></p><p>Empresa responsable: <strong>{empresas.find(e => e.id === Number(tipo === 'estado' ? proyecto?.empresa_id : elegida))?.nombre || 'Pendiente de asignar'}</strong></p>
          {tipo !== 'estado' && <p>Tipo: {form?.clasificacion}. Principal: {form?.padre ? lista.find(p => String(p.id) === form.padre)?.nombre ?? 'Relación actual conservada' : 'Sin padre'}. {tipo === 'editar' && elegida !== String(proyecto?.empresa_id ?? '') ? 'Se solicita cambiar la empresa responsable.' : ''}</p>}
          {form?.organizar && tipo === 'editar' && <p>Proyecto #{proyecto?.id}. Tipo: {proyecto?.tipo ?? 'PROYECTO'} → {form.clasificacion}. Principal: {proyecto?.padre_id ? lista.find(p => p.id === proyecto.padre_id)?.nombre ?? 'No disponible para tu acceso' : 'Sin padre'} → {form.padre ? lista.find(p => String(p.id) === form.padre)?.nombre ?? 'Relación conservada' : 'Sin padre'}. No se cambian nombre, empresa, permisos ni operaciones.</p>}
          {tipo === 'estado' && <p>Estado: {proyecto?.estado} → {activar ? 'ACTIVO' : 'INACTIVO'}</p>}<p>Se conservarán sus referencias e historial.</p></> });
      if (!acepta || !mounted.current) return;
      const jerarquia = { tipo: form?.clasificacion ?? 'PROYECTO', padre_id: form?.padre ? Number(form.padre) : null };
      const ubicacion = form && !form.organizar ? { direccion: form.direccion.trim() || null, ubigeo: form.ubigeo } : undefined;
      let actualizado: Proyecto = tipo === 'crear' ? await crearProyecto({ nombre: texto, empresa_id: Number(elegida), ...jerarquia, ...ubicacion }) : tipo === 'editar' ? await editarNombreProyecto(proyecto!.id, texto, elegida ? Number(elegida) : undefined, jerarquia, ubicacion) : await cambiarEstadoProyecto(proyecto!.id, activar);
      // UAT-005/008: condición fiscal, código SUNAT (solo si es propio) y punto de recepción se guardan aparte, solo si cambiaron.
      if (form && !form.organizar && tipo !== 'estado' && ((form.establecimiento ?? '') !== (proyecto?.codigo_establecimiento_sunat ?? '') || (form.condicion ?? '') !== (proyecto?.clasificacion_ubicacion ?? '')
        || (form.punto ?? '').trim() !== (proyecto?.punto_recepcion ?? ''))) actualizado = await guardarRecepcionProyecto(actualizado.id, { clasificacion_ubicacion: form.condicion || null,
          codigo_establecimiento_sunat: form.establecimiento || null, punto_recepcion: (form.punto ?? '').trim() || null });
      if (!mounted.current) return;
      setLista(prev => [...prev.filter(p => p.id !== actualizado.id), actualizado].sort((a, b) => a.nombre.localeCompare(b.nombre, 'es')));
      if (form?.organizar && tipo === 'editar') {
        setSeleccionado(actualizado.id);
        setContraidos(prev => { const next = new Set(prev); if (actualizado.padre_id) next.delete(actualizado.padre_id); return next; });
      }
      if (tipo !== 'estado') setForm(null);
      setAviso(tipo === 'estado' ? activar ? 'Proyecto activado. Puedes consultarlo en Activos.' : 'Proyecto desactivado. Puedes consultarlo en Inactivos' : 'Proyecto guardado correctamente.');
      try { await onCambio?.(actualizado); } catch { if (mounted.current) setAviso('Proyecto guardado. Actualiza la vista principal para comprobar su información.'); }
    } catch (e) {
      if (mounted.current) { const mensaje = mensajeApi(e, 'No se pudo guardar el proyecto. Se conservan los datos ingresados.'); if (tipo === 'estado') setError(mensaje); else setFormError(mensaje); }
    } finally { lock.current = false; if (mounted.current) setBusy(false); }
  }
  const limpiar = () => { setBuscar(''); setEstado('ACTIVO'); setEmpresa(''); };
  const filtros = !!buscar || estado !== 'ACTIVO' || !!empresa;
  const filtrados = lista.filter(p => (estado === 'TODOS' || p.estado === estado) && (!empresa || p.empresa_id === Number(empresa)) && p.nombre.toLocaleLowerCase('es').includes(buscar.trim().toLocaleLowerCase('es')));
  const empresaNombre = (p: Proyecto) => empresas.find(e => e.id === p.empresa_id)?.nombre || 'Pendiente de asignar';
  const acciones = (p: Proyecto) => capacidades && (capacidades.crear || capacidades.editar || capacidades.cambiar_estado) ? <>
    <AccionesProyecto proyecto={p} capacidades={capacidades} busy={busy || cargando} editar={() => abrir(p)} organizar={() => abrir(p, undefined, true)} agregar={capacidades.crear && (p.tipo ?? 'PROYECTO') === 'PROYECTO' && p.estado === 'ACTIVO' && empresas.some(e => e.id === p.empresa_id && e.activo) ? () => abrir(undefined, p) : undefined} estado={() => { void aplicar('estado', p); }} />
  </> : null;
  const resumen = [['Total de proyectos', lista.length], ['Activos', lista.filter(p => p.estado === 'ACTIVO').length], ['Inactivos', lista.filter(p => p.estado !== 'ACTIVO').length], ['Empresas responsables', new Set(lista.map(p => p.empresa_id).filter(id => id != null)).size]];
  const contenido = <div className={'proyectos-gestor-body proyectos-catalogo ' + (pagina ? 'proyectos-pagina' : 'erp-dialog-body')}>
    {acceso.cargando ? <ErpState kind="loading" title="Comprobando acceso a proyectos…" /> : acceso.error || !capacidades?.ver ? <ErpState kind="error" title="No se pudo acceder a proyectos" description={acceso.error || 'No tienes permiso para consultar este catálogo.'} onRetry={acceso.recargar} /> : <>
      <section className="proyectos-summary" aria-label="Resumen de proyectos disponibles"><div className="proyectos-summary-heading"><span>Resumen del catálogo</span><small>Según tu acceso</small></div>
        <dl>{resumen.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{cargando || errorListado ? '—' : value}</dd></div>)}</dl>
      </section>
      <section className="proyectos-panel proyectos-panel-tree" aria-label="Catálogo de proyectos">
        <div className="proyectos-toolbar" role="group" aria-label="Buscar y filtrar proyectos">
          <ErpField label="Buscar proyectos" className="proyectos-busqueda"><input type="search" placeholder="Nombre del proyecto" value={buscar} disabled={busy} onChange={event => setBuscar(event.target.value)} /></ErpField>
          <ErpField label="Estado"><select value={estado} disabled={busy} onChange={event => setEstado(event.target.value)}><option value="ACTIVO">Activos</option><option value="INACTIVO">Inactivos</option><option value="TODOS">Todos</option></select></ErpField>
          <ErpField label="Empresa responsable"><select value={empresa} disabled={busy} onChange={event => setEmpresa(event.target.value)}><option value="">Todas las empresas</option>{empresas.map(e => <option key={e.id} value={e.id}>{e.nombre}</option>)}</select></ErpField>
          <div className="proyectos-toolbar-actions"><button type="button" className="erp-button proyectos-clear" disabled={busy || !filtros} onClick={limpiar}>Limpiar filtros</button>
            <button type="button" className="erp-button" disabled={busy || cargando} onClick={() => setVersion(v => v + 1)}><IconActualizar size={16} aria-hidden="true" /><span>Actualizar</span></button>
            {capacidades.editar && <button type="button" className="erp-button" disabled={busy || cargando || !lista.length} onClick={() => abrir(lista.find(p => p.id === seleccionado) ?? filtrados[0] ?? lista[0], undefined, true)}>Organizar proyectos</button>}
            {capacidades.crear && <button type="button" className="erp-button erp-button-primary" disabled={busy || cargando} onClick={() => abrir()}><IconAgregar size={16} aria-hidden="true" />Nuevo proyecto</button>}
          </div>
        </div>
        {error && <ErpState kind="error" title="No se pudo actualizar el proyecto" description={error} />}
        {aviso && <p className="proyectos-success" role="status"><IconExito size={18} aria-hidden="true" />{aviso}</p>}
        {cargando ? <ErpState kind="loading" title="Cargando proyectos…" /> : errorListado ? <ErpState kind="error" title="No se pudieron cargar proyectos" description={errorListado} onRetry={() => setVersion(v => v + 1)} /> : lista.length === 0 ? <ErpState kind="empty" title="Todavía no hay proyectos disponibles" description={capacidades.crear ? 'Crea el primer proyecto u obra de tu empresa.' : 'Aquí aparecerán las obras a las que tengas acceso.'} /> : filtrados.length === 0 ? <div className="proyectos-no-results"><ErpState kind="empty" title="Sin resultados" description="No hay proyectos que coincidan con los filtros seleccionados." /><button type="button" className="erp-button" onClick={limpiar}>Quitar filtros</button></div> : <>
          <div className="proyectos-company-tree"><p className="proyectos-form-hint proyectos-organization-guide">El árbol refleja las relaciones guardadas.{capacidades.editar ? ' Usa Organizar proyectos para elegir el tipo y el principal de cada registro; revisa y confirma el cambio.' : ''}</p>{[...new Set(filtrados.map(p => p.empresa_id ?? null))].sort((a, b) => (empresas.find(e => e.id === a)?.nombre ?? '').localeCompare(empresas.find(e => e.id === b)?.nombre ?? '', 'es')).map(id => {
            const proyectos = filtrados.filter(p => (p.empresa_id ?? null) === id);
            return <section key={id ?? 'sin-empresa'} className="proyectos-company-group" aria-label={'Proyectos de ' + empresaNombre(proyectos[0])}>
              <header><h2>{empresaNombre(proyectos[0])}</h2><span>{proyectos.length} {proyectos.length === 1 ? 'registro disponible' : 'registros disponibles'}</span></header>
              <JerarquiaProyectos proyectos={proyectos} empresaNombre={empresaNombre} acciones={acciones} contraidos={contraidos} setContraidos={setContraidos} seleccionado={seleccionado} />
            </section>;
          })}</div>
        </>}
      </section>
    </>}
  </div>;
  return <>{dialog}{pagina ? contenido : <dialog ref={modal} className="erp-dialog proyectos-gestor" aria-labelledby={title} onCancel={event => { event.preventDefault(); if (!lock.current) onCerrar(); }}>
    <header className="erp-dialog-header"><h2 id={title}>Gestionar proyectos</h2><button ref={cerrar} type="button" className="erp-button" disabled={busy} onClick={onCerrar}>Cerrar proyectos</button></header>{contenido}
  </dialog>}
    {form && (form.tipo === 'crear' ? capacidades?.crear : capacidades?.editar) && <EditorProyecto datos={form} empresas={empresas} proyectos={lista} busy={busy} error={formError} validacion={validacion}
      cambiar={data => { setForm(data); setValidacion({}); setFormError(''); }} seleccionar={proyecto => { void elegirOrganizacion(proyecto); }} cerrar={() => { void cerrarFormulario(); }} guardar={event => { event.preventDefault(); void aplicar(form.tipo, form.proyecto); }} />}
  </>;
}
