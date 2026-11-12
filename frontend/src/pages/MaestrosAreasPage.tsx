import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { CSSProperties, KeyboardEvent, ReactNode } from 'react';
import { useSearchParams } from 'react-router-dom';
import { crearAreaEmpresa, detalleArea, editarAreaEmpresa, cambiarEstadoArea, candidatosTrabajadores, fijarAlcanceRequerimientos, listarAreasEmpresa, quitarTrabajador, revocarExcepcion } from '../api/areas';
import type { AreaDetalle, AreaFila, Candidato, ExcepcionArea, ListadoAreas, UsuarioArea } from '../api/areas';
import { asociarAlmacenArea, editarArea, listarAreas as listarConfiguraciones } from '../api/areasRequerimiento';
import { mensajeApi } from '../api/client';
import {
  DlgAlmacen, DlgAsignarTrabajadores, DlgConfigsSinArea, DlgConfirmar, DlgDesactivar, DlgExcepcion, DlgHabilitar, DlgMotivo, DlgPermisosEfectivos, DlgProductos, DlgReasignar, DlgSinArea,
  DlgUsuarioArea, DlgVincular, iniciales,
} from '../components/areas/AreasDialogos';
import './MaestrosAreasPage.css';

type Tab = 'general' | 'personas' | 'req' | 'alm';
type Dialogo = { tipo: 'asignar' | 'reasignar' | 'desactivar' | 'reactivar' | 'habilitar' | 'vincular' | 'almacen' | 'sinArea' | 'configs' }
  | { tipo: 'usuario' | 'efectivos'; usuario: UsuarioArea } | { tipo: 'quitar'; trabajador: { id: number; nombre: string } }
  | { tipo: 'productos'; almacen: { id: number; codigo: string }; ids: number[] } | { tipo: 'catalogo' | 'asociacion'; almacenId: number; codigo: string; activo: boolean; abierto: boolean }
  | { tipo: 'requerimientos'; habilitar: boolean } | { tipo: 'alcance'; solo: boolean } | { tipo: 'excepcion' } | { tipo: 'revocar'; excepcion: ExcepcionArea };
interface Formulario { codigo: string; nombre: string; descripcion: string; superior: string; responsable: string }
const TABS_ORG: [Tab, string][] = [['general', 'Información general'], ['personas', 'Personas']], TABS_ABS: [Tab, string][] = [['req', 'Requerimientos'], ['alm', 'Almacenes y productos']];
const ROLES: Record<string, string> = { ADMIN: 'Administrador', ALMACEN: 'Almacén', HSE: 'HSE', CONTABILIDAD: 'Contabilidad', CONSULTA: 'Consulta', PROVEEDOR: 'Proveedor' };

const EstadoBadge = ({ a }: { a: AreaFila }) => a.activo ? <span className="ar-badge b-ok"><i />Activa</span> : <span className="ar-badge b-neu"><i />Inactiva</span>;
const SistemaBadge = ({ a }: { a: AreaFila }) => a.sistema ? <span className="ar-badge b-sis" title="Área del sistema: código protegido">🔒 {a.sistema === 'TECNICA' ? 'Técnica' : 'Del sistema'}</span> : null;
function ReqBadge({ a }: { a: AreaFila }) {
  if (a.sistema === 'TECNICA') return <span className="mut peq-t">No aplica</span>;
  const c = a.configuracion;
  if (!c) return <span className="ar-badge b-neu">Sin configurar</span>;
  return c.habilitada ? <><span className="ar-badge b-abs"><i />Habilitados</span><small>{c.almacenes} alm.{c.pendientes ? ` · ${c.pendientes} pend.` : ''}</small></>
    : <><span className="ar-badge b-neu">Deshabilitados</span><small>{c.total} en historial</small></>;
}
const plural = (n: number, uno: string, varios: string) => `${n} ${n === 1 ? uno : varios}`;
const BLOQUEOS: Record<string, [string, string]> = { usuarios: ['usuario activo', 'usuarios activos'], trabajadores: ['trabajador activo', 'trabajadores activos'], subareas: ['subárea activa', 'subáreas activas'],
  subunidades: ['subunidad activa', 'subunidades activas'], pendientes: ['requerimiento pendiente', 'requerimientos pendientes'] };

export function MaestrosAreasPage() {
  const [params, setParams] = useSearchParams();
  const seleccion = Number(params.get('area')) || null, tab = (params.get('tab') as Tab) || 'general';
  const [listado, setListado] = useState<ListadoAreas>(), [detalle, setDetalle] = useState<AreaDetalle>(), [error, setError] = useState(''), [cargando, setCargando] = useState(true);
  const [version, setVersion] = useState(0), [aviso, setAviso] = useState(''), [dialogo, setDialogo] = useState<Dialogo | null>(null);
  const [modo, setModo] = useState<'nueva' | 'editar' | null>(null), [creada, setCreada] = useState<number | null>(null);
  const [buscar, setBuscar] = useState(''), [estado, setEstado] = useState('activas'), [req, setReq] = useState('todos'), [tecnicas, setTecnicas] = useState(false);
  const [productosPorAlmacen, setProductosPorAlmacen] = useState<Record<number, number[]>>({});
  const caps = listado?.capacidades, ro = !caps?.gestionar, cfgRo = !caps?.configurar_requerimientos;

  useEffect(() => {
    let activo = true;
    void listarAreasEmpresa().then(r => { if (activo) { setListado(r); setError(''); } }).catch(e => { if (activo) setError(mensajeApi(e)); }).finally(() => { if (activo) setCargando(false); });
    return () => { activo = false; };
  }, [version]);
  useEffect(() => {
    if (!seleccion) { setDetalle(undefined); return; }
    let activo = true;
    void detalleArea(seleccion).then(r => { if (activo) setDetalle(r); }).catch(e => { if (activo) { setDetalle(undefined); setError(mensajeApi(e)); } });
    return () => { activo = false; };
  }, [seleccion, version]);
  const configId = detalle?.configuracion?.id;
  useEffect(() => {
    // Las listas de productos solo las ve quien puede configurar requerimientos (permiso existente de almacenes).
    if (!configId || cfgRo || tab !== 'alm') return;
    let activo = true;
    void listarConfiguraciones().then(r => { const c = r.find(x => x.id === configId); if (activo && c) setProductosPorAlmacen(Object.fromEntries(c.almacenes.map(a => [a.almacen_id, a.producto_ids]))); }).catch(() => {});
    return () => { activo = false; };
  }, [configId, cfgRo, tab, version]);

  const ir = useCallback((cambios: Record<string, string | null>) => setParams(p => { const n = new URLSearchParams(p); for (const [k, v] of Object.entries(cambios)) { if (v === null) n.delete(k); else n.set(k, v); } return n; }), [setParams]);
  const recargar = (texto?: string) => { if (texto) setAviso(texto); setVersion(v => v + 1); setDialogo(null); };
  const elegir = (id: number) => { setModo(null); setCreada(null); setAviso(''); ir({ area: String(id), tab: 'general' }); };

  const areas = useMemo(() => listado?.areas ?? [], [listado]);
  const visibles = useMemo(() => {
    const t = buscar.trim().toLowerCase();
    return areas.filter(a => (tecnicas || a.sistema !== 'TECNICA') && (estado === 'todas' || (estado === 'activas') === a.activo)
      && (req === 'todos' || (req === 'habilitados' ? !!a.configuracion?.habilitada : req === 'sin' ? !a.configuracion : !!a.configuracion && !a.configuracion.habilitada))
      && (!t || [a.nombre, a.codigo, a.responsable?.nombre ?? ''].some(x => x.toLowerCase().includes(t))));
  }, [areas, buscar, estado, req, tecnicas]);
  const ocultasTecnicas = areas.filter(a => a.sistema === 'TECNICA').length;
  const ind = listado?.indicadores;
  const filaSel = modo === 'nueva' ? null : seleccion;
  const detalleVisible = !!(modo || (seleccion && detalle));

  function teclaFila(e: KeyboardEvent<HTMLTableRowElement>, id: number) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); elegir(id); } }

  return <div className={`kx-page areas-page${detalleVisible ? ' ar-detalle' : ''}`}>
    <header className="ar-ph"><div><h1>Áreas de la empresa</h1><p>Organiza a tu personal y define qué áreas piden materiales y a qué almacenes. Pertenecer a un área no otorga permisos.</p></div>
      <div className="ac">{caps && (ro ? <span className="ar-badge b-neu" title="Tienes el permiso areas.ver, no areas.gestionar">Solo lectura</span>
        : <button type="button" className="btn btp" onClick={() => { setModo('nueva'); setAviso(''); }}>Nueva área</button>)}</div></header>
    {ind && <section className="ar-kpis" aria-label="Indicadores de áreas">
      <button type="button" className="ar-kpi" aria-pressed={estado === 'activas'} onClick={() => setEstado(estado === 'activas' ? 'todas' : 'activas')}
        aria-label={`Áreas activas: ${ind.areas_activas} de ${ind.areas_total}. ${estado === 'activas' ? 'Mostrar todas' : 'Mostrar solo activas'}`}>
        <span className="l">Áreas activas</span><b>{ind.areas_activas}</b><small>de {ind.areas_total}{ind.areas_total > ind.areas_activas ? ` · ${plural(ind.areas_total - ind.areas_activas, 'inactiva conserva', 'inactivas conservan')} historial` : ''}</small></button>
      <button type="button" className={`ar-kpi${ind.trabajadores_sin_area ? ' atn' : ''}`} disabled={ro} onClick={() => setDialogo({ tipo: 'sinArea' })}
        aria-label={`Trabajadores sin área: ${ind.trabajadores_sin_area}.${ro ? '' : ' Ver la lista'}`}>
        <span className="l">{ind.trabajadores_sin_area > 0 && <span className="ico" aria-hidden="true">! </span>}Trabajadores sin área</span><b>{ind.trabajadores_sin_area}</b><small>Asígnalos desde cada área</small></button>
      <button type="button" className="ar-kpi" aria-pressed={req === 'habilitados'} onClick={() => setReq(req === 'habilitados' ? 'todos' : 'habilitados')}
        aria-label={`Áreas que piden materiales: ${ind.areas_con_requerimientos}; ${ind.almacenes_asociados} almacenes asociados y ${ind.requerimientos_pendientes} requerimientos pendientes. Filtrar`}>
        <span className="l">Áreas que piden materiales</span><b>{ind.areas_con_requerimientos}</b><small>{plural(ind.almacenes_asociados, 'almacén asociado', 'almacenes asociados')} · {ind.requerimientos_pendientes} pendientes</small></button>
      <button type="button" className={`ar-kpi${ind.configuraciones_sin_area ? ' atn' : ''}`} onClick={() => setDialogo({ tipo: 'configs' })}
        aria-label={`Configuraciones de requerimientos sin área: ${ind.configuraciones_sin_area}. Ver la lista`}>
        <span className="l">{ind.configuraciones_sin_area > 0 && <span className="ico" aria-hidden="true">! </span>}Configuraciones sin área</span><b>{ind.configuraciones_sin_area}</b>
        <small>{ind.configuraciones_sin_area ? `${ind.codigos_sin_area.slice(0, 2).join(', ')} · vincúlala a un área` : 'Todas vinculadas'}</small></button>
    </section>}
    <div className="ar-filtros" role="search">
      <input className="ar-ctl ar-busq" type="search" maxLength={100} placeholder="Nombre, código o responsable" aria-label="Buscar áreas" value={buscar} onChange={e => setBuscar(e.target.value)} />
      <select className="ar-ctl" aria-label="Estado" value={estado} onChange={e => setEstado(e.target.value)}><option value="activas">Estado: activas</option><option value="inactivas">Estado: inactivas</option><option value="todas">Estado: todas</option></select>
      <select className="ar-ctl" aria-label="Requerimientos" value={req} onChange={e => setReq(e.target.value)}><option value="todos">Requerimientos: todos</option><option value="habilitados">Habilitados</option><option value="sin">Sin configurar</option><option value="deshabilitados">Deshabilitados</option></select>
      <label className="cb"><input type="checkbox" className="ar-chk" checked={tecnicas} onChange={e => setTecnicas(e.target.checked)} />Mostrar áreas técnicas</label>
      <span className="cnt" role="status">{listado ? plural(visibles.length, 'área', 'áreas') : ''}</span></div>
    {(error || aviso) && <div className="ar-avisos">{error && <p className="ar-nota error" role="alert">{error}</p>}{aviso && !detalleVisible && <p className="ar-toast" role="status"><b aria-hidden="true">✓</b><span>{aviso}</span></p>}</div>}
    <div className={`ar-cuerpo${detalleVisible ? '' : ' sin-panel'}`}>
      <section className="ar-lista" aria-label="Listado de áreas">
        {cargando && <p className="ar-pie" role="status">Cargando áreas…</p>}
        {listado && <table><caption className="vh">Áreas de la empresa</caption>
          <thead><tr className="g"><th colSpan={4} className="org">Organización</th><th className="abs">Abastecimiento</th><th aria-hidden="true" /></tr>
            <tr className="c"><th scope="col">Área</th><th scope="col" className="ar-col-resp">Responsable</th><th scope="col" className="num">Trabajadores</th><th scope="col" className="num">Usuarios</th><th scope="col">Requerimientos</th><th scope="col">Estado</th></tr></thead>
          <tbody>{visibles.map(a => <tr key={a.id} className={`fila${a.id === filaSel ? ' sel' : ''}${a.activo ? '' : ' inact'}`} tabIndex={0} aria-selected={a.id === filaSel}
            onClick={() => elegir(a.id)} onKeyDown={e => teclaFila(e, a.id)}>
            <td className={`c-area${a.nivel ? ' sub' : ''}`} style={a.nivel ? { paddingLeft: 12 + 20 * a.nivel, ['--n' as string]: a.nivel } as CSSProperties : undefined}>
              <strong>{a.nombre}</strong><small>{a.codigo}{a.sistema && <> · <span title="Área del sistema: código protegido">🔒 {a.sistema === 'TECNICA' ? 'técnica' : 'del sistema'}</span></>}</small>
              <span className="ar-movil">{plural(a.trabajadores, 'trabajador', 'trabajadores')} · {plural(a.usuarios, 'usuario', 'usuarios')}</span></td>
            <td className="ar-col-resp">{a.responsable?.nombre ?? <><span className="mut" aria-hidden="true">—</span><span className="vh">Sin responsable</span></>}</td>
            <td className="num c-per">{a.trabajadores}</td><td className="num c-usu">{a.usuarios}</td>
            <td className="abs-c c-req"><ReqBadge a={a} /></td><td className="c-est"><EstadoBadge a={a} /></td></tr>)}
            {!visibles.length && <tr><td colSpan={6} className="mut">No hay áreas con esos filtros.</td></tr>}</tbody></table>}
        {listado && <p className="ar-pie">Las subáreas se muestran bajo su área superior. Personas: trabajadores y usuarios se cuentan por separado; una misma persona puede figurar en ambos.{!tecnicas && ocultasTecnicas ? ` Oculta: ${plural(ocultasTecnicas, 'área técnica', 'áreas técnicas')} de cuentas de proveedor.` : ''}</p>}
      </section>
      {modo && <FormArea modo={modo} area={modo === 'editar' ? detalle : undefined} areas={areas} onCancelar={() => setModo(null)}
        onGuardado={(id, texto) => { setModo(null); if (texto === 'creada') { setCreada(id); setAviso(''); ir({ area: String(id), tab: 'general' }); } else setAviso(texto); setVersion(v => v + 1); }} />}
      {!modo && seleccion && detalle && <section className="ar-panel" aria-labelledby="ar-pt">
        <div className="ar-pcab"><button type="button" className="btn lnk peq solo-movil" onClick={() => ir({ area: null, tab: null })}>‹ Volver a las áreas</button>
          <div className="t"><h2 id="ar-pt">{detalle.nombre}</h2><EstadoBadge a={detalle} /><SistemaBadge a={detalle} /></div>
          <p className="cod">{detalle.codigo}{detalle.area_superior ? ` · depende de ${detalle.area_superior.nombre}` : ''}{detalle.responsable ? ` · responsable ${detalle.responsable.nombre}` : ''}</p></div>
        <Pestanas a={detalle} tab={detalle.sistema === 'TECNICA' && (tab === 'req' || tab === 'alm') ? 'general' : tab} onTab={t => ir({ tab: t })} />
        <div className="ar-pcuerpo" role="tabpanel" id="ar-tp" aria-labelledby={`ar-tab-${tab}`} tabIndex={0}>
          {aviso && <p className="ar-toast" role="status"><b aria-hidden="true">✓</b><span>{aviso}</span></p>}
          {(tab === 'general' || detalle.sistema === 'TECNICA' && tab !== 'personas') && <TabGeneral a={detalle} ro={ro} creada={creada === detalle.id} sinArea={ind?.trabajadores_sin_area ?? 0}
            onEditar={() => { setModo('editar'); setAviso(''); }} onTab={t => ir({ tab: t })} onDialogo={setDialogo} />}
          {tab === 'personas' && <TabPersonas a={detalle} ro={ro} onDialogo={setDialogo} />}
          {tab === 'req' && detalle.sistema !== 'TECNICA' && <TabRequerimientos a={detalle} ro={ro} cfgRo={cfgRo} onTab={t => ir({ tab: t })} onDialogo={setDialogo} />}
          {tab === 'alm' && detalle.sistema !== 'TECNICA' && <TabAlmacenes a={detalle} cfgRo={cfgRo} productos={productosPorAlmacen} onTab={t => ir({ tab: t })} onDialogo={setDialogo} />}
        </div></section>}
    </div>
    {dialogo && detalle && <Dialogos d={dialogo} a={detalle} areas={areas} cerrar={() => setDialogo(null)} hecho={recargar} reasignar={() => setDialogo({ tipo: 'reasignar' })} ro={ro} />}
    {dialogo?.tipo === 'sinArea' && <DlgSinArea onClose={() => setDialogo(null)} />}
    {dialogo?.tipo === 'configs' && <DlgConfigsSinArea onClose={() => setDialogo(null)} />}
  </div>;
}

function Pestanas({ a, tab, onTab }: { a: AreaFila; tab: Tab; onTab: (t: Tab) => void }) {
  const todas = [...TABS_ORG, ...(a.sistema === 'TECNICA' ? [] : TABS_ABS)].map(([k]) => k);
  const ref = useRef<HTMLDivElement>(null);
  function tecla(e: KeyboardEvent<HTMLButtonElement>) {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft' && e.key !== 'Home' && e.key !== 'End') return;
    e.preventDefault(); const i = todas.indexOf(tab);
    const n = e.key === 'Home' ? todas[0] : e.key === 'End' ? todas[todas.length - 1] : todas[(i + (e.key === 'ArrowRight' ? 1 : -1) + todas.length) % todas.length];
    onTab(n); requestAnimationFrame(() => ref.current?.querySelector<HTMLButtonElement>(`#ar-tab-${n}`)?.focus());
  }
  const boton = ([k, l]: [Tab, string]) => <button key={k} type="button" className="ar-tab" role="tab" id={`ar-tab-${k}`} aria-controls="ar-tp" aria-selected={k === tab} tabIndex={k === tab ? 0 : -1} onClick={() => onTab(k)} onKeyDown={tecla}>{l}</button>;
  return <div className="ar-tabs" role="tablist" aria-label="Secciones del área" ref={ref}>
    <div className="ar-tgrp org"><span className="ar-tgl" aria-hidden="true">Organización</span><div>{TABS_ORG.map(boton)}</div></div>
    {a.sistema !== 'TECNICA' && <div className="ar-tgrp abs"><span className="ar-tgl" aria-hidden="true">Abastecimiento</span><div>{TABS_ABS.map(boton)}</div></div>}
  </div>;
}

function TabGeneral({ a, ro, creada, sinArea, onEditar, onTab, onDialogo }: { a: AreaDetalle; ro: boolean; creada: boolean; sinArea: number; onEditar: () => void; onTab: (t: Tab) => void; onDialogo: (d: Dialogo) => void }) {
  const bloqueos = a.comprobacion?.comprobaciones.filter(c => c.estado === 'BLOQUEA') ?? [];
  return <>
    {creada && <p className="ar-toast" role="status"><b aria-hidden="true">✓</b><span><strong>Área creada.</strong> Quedó registrada en auditoría.</span></p>}
    <div className="ar-banda org">Datos organizacionales</div>
    {a.sistema === 'INICIAL' && <p className="ar-nota"><strong>Área inicial del sistema.</strong> La crea la instalación para las cuentas de administración. Su código es fijo y no se puede desactivar mientras tenga usuarios activos. Puedes cambiar su nombre y descripción.</p>}
    {a.sistema === 'TECNICA' && <p className="ar-nota"><strong>Área técnica.</strong> Agrupa las cuentas de proveedor del portal. No admite trabajadores ni requerimientos y no se puede editar ni desactivar.</p>}
    {creada && !ro && <section className="ar-sec" aria-labelledby="ar-sig"><h3 id="ar-sig">Siguientes pasos</h3><ul className="ar-pasos">
      <li><span className="ar-ck si" aria-hidden="true">✓</span><div><strong>Datos básicos</strong><small>Código {a.codigo}{a.area_superior ? ` · depende de ${a.area_superior.nombre}` : ''}</small></div><span className="vh">Completado</span></li>
      <li><span className="ar-ck pd" aria-hidden="true">2</span><div><strong>Asignar trabajadores</strong><small>{plural(sinArea, 'trabajador todavía no tiene', 'trabajadores todavía no tienen')} área</small></div><button type="button" className="btn peq" onClick={() => { onTab('personas'); onDialogo({ tipo: 'asignar' }); }}>Asignar</button></li>
      <li><span className="ar-ck pd" aria-hidden="true">3</span><div><strong>Habilitar requerimientos</strong><small>Opcional: solo si esta área pedirá materiales</small></div><button type="button" className="btn peq" onClick={() => onTab('req')}>Configurar</button></li></ul></section>}
    <section className="ar-sec" aria-labelledby="ar-dat"><h3 id="ar-dat">Datos del área{!ro && a.sistema !== 'TECNICA' && <button type="button" className="btn peq" onClick={onEditar}>Editar</button>}</h3><dl className="ar-ficha">
      <dt>Código</dt><dd>{a.codigo} <small>Identificador fijo; no se cambia después de crear el área.</small></dd><dt>Nombre</dt><dd>{a.nombre}</dd>
      <dt>Descripción</dt><dd>{a.descripcion ?? <span className="mut">Sin descripción</span>}</dd>
      <dt>Área superior</dt><dd>{a.area_superior?.nombre ?? 'Ninguna (área principal)'}</dd>
      <dt>Responsable</dt><dd>{a.responsable?.nombre ?? <span className="mut">Sin responsable</span>}<small>Trabajador de referencia. No recibe permisos por serlo.</small></dd></dl></section>
    {a.sistema !== 'TECNICA' && <section className="ar-sec" aria-labelledby="ar-est"><h3 id="ar-est">Estado</h3><div className="ar-ctrlfila"><div><strong>{a.activo ? 'Área activa' : 'Área inactiva'}</strong>
      <p>{a.activo ? 'Antes de desactivarla, Kardex comprueba usuarios, trabajadores, subáreas, requerimientos pendientes e historial.' : 'No se ofrece para nuevas personas ni requerimientos. Su historial se conserva.'}</p></div>
      {!ro && (a.activo ? <button type="button" className="btn peq peligro" onClick={() => onDialogo({ tipo: 'desactivar' })}>Desactivar…</button> : <button type="button" className="btn peq" onClick={() => onDialogo({ tipo: 'reactivar' })}>Reactivar…</button>)}</div>
      {a.activo && !ro && bloqueos.length > 0 && <p className="ar-nota aviso" style={{ marginTop: 8 }}><strong>Hoy no se puede desactivar:</strong> {bloqueos.map(b => BLOQUEOS[b.clave] ? plural(b.cantidad, ...BLOQUEOS[b.clave]) : b.texto).join(', ')}.</p>}</section>}
    <p className="ar-nota info"><strong>El área no da permisos.</strong> Lo que cada persona puede hacer depende de su rol y de sus alcances (Administración → Usuarios).</p>
  </>;
}

function TabPersonas({ a, ro, onDialogo }: { a: AreaDetalle; ro: boolean; onDialogo: (d: Dialogo) => void }) {
  const activos = a.personas_trabajadores.filter(t => t.activo), inactivos = a.personas_trabajadores.length - activos.length;
  const [todos, setTodos] = useState(false), lista = todos ? a.personas_trabajadores : activos.slice(0, 8);
  return <>
    <div className="ar-banda org">Personas del área<span>{plural(a.trabajadores, 'trabajador', 'trabajadores')} · {plural(a.usuarios, 'usuario', 'usuarios')}</span></div>
    <section className="ar-sec" aria-labelledby="ar-trab"><h3 id="ar-trab">Trabajadores <span className="ar-badge b-neu">{activos.length}</span>
      {!ro && a.sistema !== 'TECNICA' && a.activo && <button type="button" className="btn peq" onClick={() => onDialogo({ tipo: 'asignar' })}>Asignar trabajadores</button>}</h3>
      {!a.personas_trabajadores.length ? <p className="ar-nota" style={{ textAlign: 'center', padding: 20 }}><strong>Esta área todavía no tiene trabajadores.</strong><br />Asigna trabajadores existentes; no se asignan por coincidencia de texto.</p>
        : <ul className="ar-personas">{lista.map(t => <li key={t.id}><span className="ar-av" aria-hidden="true">{iniciales(t.nombre)}</span>
          <div className="q"><strong>{t.nombre}</strong><small>{t.cargo ?? 'Sin cargo'}{t.documento ? ` · Doc. ${t.documento}` : ''}</small></div>
          {t.responsable && <span className="ar-badge b-pri">Responsable</span>}{!t.activo && <span className="ar-badge b-neu">Inactivo</span>}
          {!ro && t.activo && !t.responsable && <span className="acc"><button type="button" className="btn lnk peq" aria-label={`Quitar a ${t.nombre} del área`} onClick={() => onDialogo({ tipo: 'quitar', trabajador: t })}>Quitar</button></span>}</li>)}</ul>}
      {(activos.length > 8 || inactivos > 0) && <button type="button" className="btn lnk peq" onClick={() => setTodos(!todos)} aria-expanded={todos}>{todos ? 'Ver menos' : `Ver los ${a.personas_trabajadores.length} trabajadores${inactivos ? ` (${inactivos} inactivos conservan el área)` : ''}`}</button>}</section>
    <section className="ar-sec" aria-labelledby="ar-usu"><h3 id="ar-usu">Usuarios del sistema <span className="ar-badge b-neu">{a.personas_usuarios.filter(u => u.activo).length}</span></h3>
      {a.personas_usuarios.length ? <ul className="ar-personas">{a.personas_usuarios.map(u => <li key={u.id}><span className="ar-av" aria-hidden="true">{iniciales(u.nombre)}</span>
        <div className="q"><strong>{u.nombre}</strong><small>{u.username} · Rol {ROLES[u.rol] ?? u.rol} · {plural(u.proyectos, 'proyecto', 'proyectos')}{u.activo ? '' : ' · inactivo'}</small></div>
        <span className="acc"><button type="button" className="btn lnk peq" onClick={() => onDialogo({ tipo: 'efectivos', usuario: u })} aria-label={`Permisos efectivos de ${u.nombre}`}>Permisos efectivos</button>
          {!ro && !u.propio && u.rol !== 'PROVEEDOR' && <button type="button" className="btn lnk peq" onClick={() => onDialogo({ tipo: 'usuario', usuario: u })} aria-label={`Cambiar área de ${u.nombre}`}>Cambiar área</button>}</span></li>)}</ul>
        : <p className="mut peq-t">Ninguna cuenta pertenece a esta área. Las cuentas se crean en Administración → Usuarios.</p>}
      <p className="ar-nota" style={{ marginTop: 8 }}>Trabajadores y usuarios se muestran por separado: una cuenta de usuario no está enlazada a una ficha de trabajador. Cambiar de área a una persona no cambia su rol, sus proyectos ni sus permisos.</p></section>
  </>;
}

function BandaAbs({ a }: { a: AreaFila }) {
  return <div className="ar-banda abs">Configuración de requerimientos{a.configuracion && <span>Configuración {a.configuracion.codigo}</span>}</div>;
}

function TabRequerimientos({ a, ro, cfgRo, onTab, onDialogo }: { a: AreaDetalle; ro: boolean; cfgRo: boolean; onTab: (t: Tab) => void; onDialogo: (d: Dialogo) => void }) {
  const c = a.configuracion, puede = !ro && !cfgRo;
  if (!c) return <><BandaAbs a={a} /><p className="ar-nota" style={{ padding: 16 }}><strong>Esta área todavía no pide materiales.</strong> Habilítalo solo si sus personas registrarán requerimientos.</p>
    {puede && a.activo && <><div className="ar-ctrlfila"><div><strong>Habilitar requerimientos</strong><p>Crea la configuración de requerimientos de esta área. Después asocias los almacenes.</p></div><button type="button" className="btn peq" onClick={() => onDialogo({ tipo: 'habilitar' })}>Habilitar…</button></div>
      <div className="ar-ctrlfila"><div><strong>Vincular una configuración existente</strong><p>Para configuraciones creadas antes, que todavía no tienen área. Kardex no las vincula por parecido de nombres: eliges tú.</p></div><button type="button" className="btn peq" onClick={() => onDialogo({ tipo: 'vincular' })}>Elegir…</button></div></>}
    {!puede && <p className="mut peq-t">Configurar requerimientos exige administrar áreas y almacenes.</p>}</>;
  return <><BandaAbs a={a} />
    <div className="ar-mini"><div><b>{c.almacenes}</b><span>Almacenes asociados</span></div><div><b>{c.total}</b><span>Requerimientos registrados</span></div><div><b>{c.pendientes}</b><span>Pendientes de atender</span></div></div>
    <section className="ar-sec" aria-labelledby="ar-sol"><h3 id="ar-sol">Solicitud de materiales</h3><div className="ar-ctrlfila"><div><strong id="ar-sw-req">Puede registrar requerimientos</strong><p>Si se apaga, el área deja de aparecer al crear un requerimiento. Los registrados y su historial se conservan.{!a.activo ? ' El área está inactiva: reactívala antes de habilitarlos.' : ''}</p></div>
      <button type="button" className="ar-sw" role="switch" aria-checked={c.habilitada} aria-labelledby="ar-sw-req" disabled={!puede || (!c.habilitada && !a.activo)} onClick={() => onDialogo({ tipo: 'requerimientos', habilitar: !c.habilitada })} /></div></section>
    <section className="ar-sec" aria-labelledby="ar-quien"><h3 id="ar-quien">¿Quién puede pedir a nombre de esta área?</h3>
      <div role="radiogroup" aria-labelledby="ar-quien">
        <label className={`ar-radio ${c.solo_usuarios_area ? '' : 'on'}`}><input type="radio" name="ar-quien" checked={!c.solo_usuarios_area} disabled={!puede} onChange={() => onDialogo({ tipo: 'alcance', solo: false })} /><div><strong>Cualquier usuario con permiso para crear requerimientos</strong><p>Funcionamiento habitual de Kardex.</p></div></label>
        <label className={`ar-radio ${c.solo_usuarios_area ? 'on' : ''}`}><input type="radio" name="ar-quien" checked={c.solo_usuarios_area} disabled={!puede || (!c.solo_usuarios_area && !a.activo)} aria-describedby="ar-solo" onChange={() => onDialogo({ tipo: 'alcance', solo: true })} />
          <div><strong>Solo usuarios de esta área</strong><p id="ar-solo">{plural(a.personas_usuarios.filter(u => u.activo).length, 'usuario activo', 'usuarios activos')} del área y quienes tengan una excepción. Lo aplica el servidor al registrar; también necesitan permiso para crear requerimientos.</p></div></label></div></section>
    <section className="ar-sec" aria-labelledby="ar-exc"><h3 id="ar-exc">Excepciones <span className="ar-badge b-neu">{c.excepciones?.length ?? 0}</span>{puede && a.activo && <button type="button" className="btn peq" onClick={() => onDialogo({ tipo: 'excepcion' })}>Agregar excepción</button>}</h3>
      {c.excepciones?.length ? <ul className="ar-personas">{c.excepciones.map(x => <li key={`${x.usuario_id}-${x.alcance}`}><span className="ar-av" aria-hidden="true">{iniciales(x.nombre)}</span>
        <div className="q"><strong>{x.nombre}</strong><small>{x.username} · {x.alcance === 'EMPRESA' ? 'todas las áreas restringidas' : 'solo esta área'}{x.activo ? '' : ' · cuenta inactiva'}</small></div>
        {puede && <span className="acc"><button type="button" className="btn lnk peq" aria-label={`Revocar la excepción de ${x.nombre}`} onClick={() => onDialogo({ tipo: 'revocar', excepcion: x })}>Revocar</button></span>}</li>)}</ul>
        : <p className="mut peq-t">Ninguna. {c.solo_usuarios_area ? 'Solo piden los usuarios del área.' : 'Solo se aplican cuando el área está restringida a sus usuarios.'}</p>}</section>
    <p className="ar-nota">Los almacenes y productos que se pueden pedir están en <button type="button" className="btn lnk peq" onClick={() => onTab('alm')}>Almacenes y productos</button>.</p></>;
}

function TabAlmacenes({ a, cfgRo, productos, onTab, onDialogo }: { a: AreaDetalle; cfgRo: boolean; productos: Record<number, number[]>; onTab: (t: Tab) => void; onDialogo: (d: Dialogo) => void }) {
  const c = a.configuracion;
  if (!c) return <><BandaAbs a={a} /><p className="ar-nota">Primero habilita los requerimientos de esta área en la pestaña <button type="button" className="btn lnk peq" onClick={() => onTab('req')}>Requerimientos</button>.</p></>;
  const almacenes = c.detalle_almacenes ?? [];
  return <><BandaAbs a={a} />
    <section className="ar-sec" aria-labelledby="ar-alms"><h3 id="ar-alms">Almacenes a los que puede pedir{!cfgRo && a.activo && <button type="button" className="btn peq" onClick={() => onDialogo({ tipo: 'almacen' })}>Asociar almacén</button>}</h3>
      {!almacenes.length && <p className="ar-nota">Sin almacenes asociados: esta área no aparece al crear requerimientos.</p>}
      {almacenes.map(w => <div key={w.almacen_id} className={`ar-alm${w.activo ? '' : ' off'}`}>
        <div className="c"><div><strong id={`ar-w-${w.almacen_id}`}>{w.codigo} · {w.nombre}</strong><small>{w.activo ? 'Asociación activa' : 'Asociación desactivada · se conserva para el historial'}{w.almacen_activo ? '' : ' · almacén inactivo'}</small></div>
          <button type="button" className="ar-sw" role="switch" aria-checked={w.activo} aria-label={`Asociación activa con ${w.codigo}`} disabled={cfgRo} onClick={() => onDialogo({ tipo: 'asociacion', almacenId: w.almacen_id, codigo: w.codigo, activo: w.activo, abierto: w.catalogo_abierto })} /></div>
        {w.activo && <div className="d"><span>Productos:</span><div className="ar-seg" role="group" aria-label={`Catálogo de ${w.codigo}`}>
          <button type="button" aria-pressed={w.catalogo_abierto} disabled={cfgRo || w.catalogo_abierto} onClick={() => onDialogo({ tipo: 'catalogo', almacenId: w.almacen_id, codigo: w.codigo, activo: true, abierto: false })}>Todos los activos</button>
          <button type="button" aria-pressed={!w.catalogo_abierto} disabled={cfgRo || !w.catalogo_abierto} onClick={() => onDialogo({ tipo: 'catalogo', almacenId: w.almacen_id, codigo: w.codigo, activo: true, abierto: true })}>Solo una lista</button></div>
          {!w.catalogo_abierto && <span className="mut">{plural(w.productos, 'producto', 'productos')}</span>}
          {!cfgRo && !w.catalogo_abierto && <button type="button" className="btn peq" onClick={() => onDialogo({ tipo: 'productos', almacen: { id: w.almacen_id, codigo: w.codigo }, ids: productos[w.almacen_id] ?? [] })}>Elegir productos</button>}</div>}
      </div>)}</section>
    <p className="ar-nota">Abrir el catálogo pide confirmación: el área podrá pedir cualquier producto activo de ese almacén. Asociar un almacén no da permiso para ver su stock.</p></>;
}

function Dialogos({ d, a, areas, cerrar, hecho, reasignar, ro }: { d: Dialogo; a: AreaDetalle; areas: AreaFila[]; cerrar: () => void; hecho: (texto?: string) => void; reasignar: () => void; ro: boolean }): ReactNode {
  const c = a.configuracion;
  switch (d.tipo) {
    case 'asignar': return <DlgAsignarTrabajadores area={a} onClose={cerrar} onHecho={hecho} />;
    case 'reasignar': return <DlgReasignar area={a} areas={areas} trabajadores={a.personas_trabajadores} onClose={cerrar} onHecho={hecho} />;
    case 'desactivar': return <DlgDesactivar area={a} puedeReasignar={!ro} onClose={cerrar} onHecho={hecho} onReasignar={reasignar} />;
    case 'reactivar': return <DlgConfirmar titulo={`Reactivar ${a.nombre}`} etiqueta="Reactivar área" cuerpo={<p>El área volverá a ofrecerse para personas. Si tenía requerimientos, siguen deshabilitados hasta que los habilites.</p>}
      accion={() => cambiarEstadoArea(a.id, true, null)} onClose={cerrar} onHecho={() => hecho(`${a.nombre} está activa de nuevo.`)} />;
    case 'usuario': return <DlgUsuarioArea usuario={d.usuario} area={a} areas={areas} onClose={cerrar} onHecho={hecho} />;
    case 'efectivos': return <DlgPermisosEfectivos usuarioId={d.usuario.id} onClose={cerrar} />;
    case 'quitar': return <DlgConfirmar titulo={`Quitar a ${d.trabajador.nombre}`} etiqueta="Quitar del área" peligro cuerpo={<p>Quedará sin área. No cambia su cargo, sus proyectos ni sus permisos.</p>}
      accion={() => quitarTrabajador(a.id, d.trabajador.id)} onClose={cerrar} onHecho={() => hecho(`${d.trabajador.nombre} quedó sin área.`)} />;
    case 'habilitar': return <DlgHabilitar area={a} onClose={cerrar} onHecho={hecho} />;
    case 'vincular': return <DlgVincular area={a} onClose={cerrar} onHecho={hecho} />;
    case 'almacen': return c ? <DlgAlmacen area={a} configId={c.id} asociados={(c.detalle_almacenes ?? []).map(w => w.almacen_id)} onClose={cerrar} onHecho={hecho} /> : null;
    case 'productos': return c ? <DlgProductos area={a} configId={c.id} almacen={d.almacen} iniciales={d.ids} onClose={cerrar} onHecho={hecho} /> : null;
    case 'requerimientos': return c ? <DlgConfirmar titulo={d.habilitar ? 'Habilitar requerimientos' : 'Deshabilitar requerimientos'} etiqueta={d.habilitar ? 'Habilitar' : 'Deshabilitar'} peligro={!d.habilitar}
      cuerpo={<p>{d.habilitar ? 'El área volverá a aparecer al crear un requerimiento (si tiene almacenes asociados).' : 'El área deja de aparecer al crear un requerimiento. Los registrados y su historial se conservan.'}</p>}
      accion={() => editarArea(c.id, c.nombre, d.habilitar)} onClose={cerrar} onHecho={() => hecho(d.habilitar ? 'Requerimientos habilitados.' : 'Requerimientos deshabilitados.')} /> : null;
    case 'alcance': return c ? <DlgMotivo titulo={d.solo ? `Restringir ${a.nombre} a sus usuarios` : `Abrir ${a.nombre} a cualquier usuario`} etiqueta={d.solo ? 'Restringir' : 'Abrir'} peligro={d.solo}
      cuerpo={<p>{d.solo ? `Desde ahora solo registrarán requerimientos a nombre de ${a.nombre} sus usuarios y quienes tengan una excepción. Los requerimientos ya registrados no cambian y siguen su trámite.`
        : `Cualquier usuario con permiso para crear requerimientos podrá pedir a nombre de ${a.nombre}. Las excepciones se conservan sin efecto hasta volver a restringir.`}</p>}
      accion={motivo => fijarAlcanceRequerimientos(a.id, d.solo, motivo)} onClose={cerrar} onHecho={() => hecho(d.solo ? 'Área restringida a sus usuarios.' : 'Área abierta a cualquier usuario con permiso.')} /> : null;
    case 'excepcion': return <DlgExcepcion area={a} onClose={cerrar} onHecho={hecho} />;
    case 'revocar': return <DlgMotivo titulo={`Revocar la excepción de ${d.excepcion.nombre}`} etiqueta="Revocar" peligro
      cuerpo={<p>{d.excepcion.alcance === 'EMPRESA' ? 'Dejará de poder pedir a nombre de todas las áreas restringidas a las que no pertenece.' : `Dejará de poder pedir a nombre de ${a.nombre}.`} Sus requerimientos ya registrados no cambian.</p>}
      accion={motivo => revocarExcepcion(a.id, d.excepcion.usuario_id, d.excepcion.alcance === 'EMPRESA', motivo)} onClose={cerrar} onHecho={() => hecho('Excepción revocada.')} />;
    case 'catalogo': return c ? <DlgConfirmar titulo={d.abierto ? `Restringir ${d.codigo} a una lista` : `Abrir el catálogo de ${d.codigo}`} etiqueta={d.abierto ? 'Restringir a lista' : 'Abrir catálogo'} peligro={!d.abierto}
      cuerpo={<p>{d.abierto ? 'Solo se podrán pedir los productos de la lista. La lista se conserva.' : `${a.nombre} podrá pedir todos los productos activos de ${d.codigo}, no solo los de la lista. La lista se conserva.`}</p>}
      accion={() => asociarAlmacenArea(c.id, d.almacenId, true, !d.abierto)} onClose={cerrar} onHecho={() => hecho(d.abierto ? 'Catálogo restringido a la lista.' : 'Catálogo abierto.')} /> : null;
    case 'asociacion': return c ? <DlgConfirmar titulo={d.activo ? `Desactivar asociación con ${d.codigo}` : `Activar asociación con ${d.codigo}`} etiqueta={d.activo ? 'Desactivar' : 'Activar'} peligro={d.activo}
      cuerpo={<p>{d.activo ? 'No se podrán crear requerimientos nuevos para este almacén desde esta área. Los existentes se conservan.' : 'El área podrá volver a pedir a este almacén con su catálogo actual.'}</p>}
      accion={() => asociarAlmacenArea(c.id, d.almacenId, !d.activo, d.abierto)} onClose={cerrar} onHecho={() => hecho(d.activo ? 'Asociación desactivada.' : 'Asociación activada.')} /> : null;
    default: return null;
  }
}

function FormArea({ modo, area, areas, onCancelar, onGuardado }: { modo: 'nueva' | 'editar'; area?: AreaDetalle; areas: AreaFila[]; onCancelar: () => void; onGuardado: (id: number, texto: string) => void }) {
  const inicial = modo === 'nueva' || !area;
  const [f, setF] = useState<Formulario>(() => inicial ? { codigo: '', nombre: '', descripcion: '', superior: '', responsable: '' }
    : { codigo: area.codigo, nombre: area.nombre, descripcion: area.descripcion ?? '', superior: area.area_superior ? String(area.area_superior.id) : '', responsable: area.responsable ? String(area.responsable.id) : '' });
  const [trabajadores, setTrabajadores] = useState<Candidato[]>([]), [error, setError] = useState(''), [errCodigo, setErrCodigo] = useState(''), [ocupado, setOcupado] = useState(false);
  const lock = useRef(false), sistemaInicial = area?.sistema === 'INICIAL';
  useEffect(() => { let a = true; void candidatosTrabajadores('', 'todos').then(r => { if (a) setTrabajadores(r.items); }).catch(() => {}); return () => { a = false; }; }, []);
  // Áreas superiores posibles: activas, no técnicas, distintas de esta y fuera de su descendencia.
  const descendientes = useMemo(() => {
    const s = new Set<number>(); if (!area) return s;
    let cambio = true; s.add(area.id);
    while (cambio) { cambio = false; for (const x of areas) if (x.area_superior && s.has(x.area_superior.id) && !s.has(x.id)) { s.add(x.id); cambio = true; } }
    return s;
  }, [area, areas]);
  const superiores = areas.filter(x => x.activo && x.sistema !== 'TECNICA' && !descendientes.has(x.id));
  const responsables = area?.responsable && !trabajadores.some(t => t.id === area.responsable?.id) ? [{ id: area.responsable.id, nombre: area.responsable.nombre ?? '', cargo: null } as Candidato, ...trabajadores] : trabajadores;
  async function guardar() {
    if (lock.current) return;
    lock.current = true; setOcupado(true); setError(''); setErrCodigo('');
    const datos = { nombre: f.nombre.trim(), descripcion: f.descripcion.trim() || null, area_superior_id: f.superior ? Number(f.superior) : null, responsable_trabajador_id: f.responsable ? Number(f.responsable) : null };
    try {
      if (modo === 'nueva') { const r = await crearAreaEmpresa({ ...datos, codigo: f.codigo.trim().toUpperCase() }); onGuardado(r.id, 'creada'); }
      else if (area) { await editarAreaEmpresa(area.id, datos); onGuardado(area.id, 'Cambios guardados y registrados en auditoría.'); }
    } catch (e) { const m = mensajeApi(e); if (/código/i.test(m)) setErrCodigo(m); else setError(m); } finally { lock.current = false; setOcupado(false); }
  }
  const codigoValido = /^[A-Za-z0-9][A-Za-z0-9_-]{1,49}$/.test(f.codigo.trim());
  return <section className="ar-panel" aria-labelledby="ar-ft"><form className="ar-panel" style={{ border: 0, flex: 1 }} onSubmit={e => { e.preventDefault(); void guardar(); }}>
    <div className="ar-pcab"><button type="button" className="btn lnk peq solo-movil" onClick={onCancelar}>‹ Volver a las áreas</button><div className="t"><h2 id="ar-ft">{modo === 'nueva' ? 'Nueva área' : `Editar ${area?.nombre}`}</h2></div>
      <p className="cod">{modo === 'nueva' ? 'Solo datos básicos. Personas, requerimientos y almacenes se configuran después.' : 'Los cambios quedan registrados en auditoría.'}</p></div>
    <fieldset className="ar-pcuerpo" style={{ marginTop: 8, border: 0, minInlineSize: 0 }} disabled={ocupado}>
      {(error || errCodigo) && <div className="ar-nota error" role="alert"><strong>Revisa {errCodigo && error ? '2 campos' : '1 campo'}:</strong> {errCodigo ? 'el código.' : error}</div>}
      <div className="ar-banda org">Datos organizacionales</div>
      <div className="ar-campos">
        <div className="ar-campo"><label htmlFor="ar-f1">Código *</label><input id="ar-f1" className="ar-ctl" required maxLength={50} value={f.codigo} disabled={modo !== 'nueva'} aria-invalid={!!errCodigo} aria-describedby="ar-f1e"
          onChange={e => { setErrCodigo(''); setF({ ...f, codigo: e.target.value.toUpperCase() }); }} />
          {errCodigo ? <small id="ar-f1e" className="err">{errCodigo}</small> : <small id="ar-f1e">{modo === 'nueva' ? 'Único en tu empresa. Mayúsculas, números y guion. No se cambia después.' : 'Identificador fijo; no se puede cambiar.'}</small>}</div>
        <div className="ar-campo"><label htmlFor="ar-f2">Nombre *</label><input id="ar-f2" className="ar-ctl" required minLength={2} maxLength={150} value={f.nombre} onChange={e => setF({ ...f, nombre: e.target.value })} /></div>
        <div className="ar-campo ancho"><label htmlFor="ar-f3">Descripción</label><textarea id="ar-f3" className="ar-ctl" rows={2} maxLength={500} value={f.descripcion} onChange={e => setF({ ...f, descripcion: e.target.value })} /></div>
        <div className="ar-campo"><label htmlFor="ar-f4">Área superior</label><select id="ar-f4" className="ar-ctl" value={f.superior} disabled={sistemaInicial} aria-describedby="ar-f4a" onChange={e => setF({ ...f, superior: e.target.value })}>
          <option value="">Ninguna (área principal)</option>{superiores.map(x => <option key={x.id} value={x.id}>{'· '.repeat(x.nivel)}{x.nombre}</option>)}</select><small id="ar-f4a">Sirve para ordenar. No hereda permisos.</small></div>
        <div className="ar-campo"><label htmlFor="ar-f5">Responsable</label><select id="ar-f5" className="ar-ctl" value={f.responsable} disabled={sistemaInicial} aria-describedby="ar-f5a" onChange={e => setF({ ...f, responsable: e.target.value })}>
          <option value="">Sin responsable</option>{responsables.map(t => <option key={t.id} value={t.id}>{t.nombre}{t.cargo ? ` · ${t.cargo}` : ''}</option>)}</select><small id="ar-f5a">Trabajador activo. Opcional. No recibe permisos.</small></div>
      </div>
      {sistemaInicial && <p className="ar-nota">En el área inicial del sistema solo se cambian el nombre y la descripción.</p>}
      <p className="ar-nota info"><strong>El área no da permisos.</strong> Crear o editar un área no cambia el acceso de nadie.</p>
    </fieldset>
    <div className="ar-pfoot"><button type="button" className="btn" disabled={ocupado} onClick={onCancelar}>Cancelar</button>
      <button type="submit" className="btn btp" disabled={ocupado || f.nombre.trim().length < 2 || (modo === 'nueva' && !codigoValido)}>{ocupado ? 'Guardando…' : modo === 'nueva' ? 'Crear área' : 'Guardar cambios'}</button></div>
  </form></section>;
}
