import { useEffect, useId, useMemo, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import {
  asignarTrabajadores, cambiarAreaUsuario, cambiarEstadoArea, candidatosExcepcion, candidatosTrabajadores, comprobarDesactivacion, configuracionesSinArea, crearConfiguracion,
  otorgarExcepcion, permisosEfectivos, vincularConfiguracion,
} from '../../api/areas';
import type { AreaFila, Candidato, CandidatoExcepcion, ConfigSinArea, PermisosEfectivos, ResultadoComprobacion, TrabajadorArea, UsuarioArea } from '../../api/areas';
import { asociarAlmacenArea, fijarProductosArea } from '../../api/areasRequerimiento';
import { listarAlmacenes } from '../../api/almacenes';
import type { Almacen } from '../../api/almacenes';
import { mensajeApi } from '../../api/client';
import { consultarProductosCompra } from '../../api/compras';
import { responsibilities } from '../../pages/roleResponsibilities';

/** Diálogo nativo (showModal): el fondo queda inerte, Escape cierra y el foco vuelve al control que lo abrió. */
export function Dialogo({ titulo, descripcion, variante = '', ocupado = false, onClose, pie, children }: {
  titulo: string; descripcion?: ReactNode; variante?: '' | 'ang' | 'der'; ocupado?: boolean; onClose: () => void; pie: ReactNode; children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null), id = useId();
  useEffect(() => {
    const d = ref.current, previo = document.activeElement as HTMLElement | null;
    d?.showModal();
    d?.querySelector<HTMLElement>('[data-foco], .cu :is(input,select,textarea,button):not(:disabled)')?.focus();
    return () => { d?.close(); if (previo?.isConnected) previo.focus(); };
  }, []);
  return <dialog ref={ref} className={`ar-dlg ${variante}`} aria-labelledby={`${id}t`} aria-describedby={descripcion ? `${id}d` : undefined}
    onCancel={e => { e.preventDefault(); if (!ocupado) onClose(); }}
    onKeyDown={e => {
      // El foco no sale del diálogo con Tab (el modal nativo lo dejaría pasar a la barra del navegador).
      if (e.key !== 'Tab') return;
      const controles = [...(ref.current?.querySelectorAll<HTMLElement>('button, input, select, textarea, a[href], [tabindex]:not([tabindex="-1"])') ?? [])]
        .filter(x => !x.matches(':disabled') && x.getClientRects().length > 0);
      const primero = controles[0], ultimo = controles.at(-1);
      if (!primero || !ultimo) { e.preventDefault(); return; }
      if (e.shiftKey ? document.activeElement === primero : document.activeElement === ultimo) { e.preventDefault(); (e.shiftKey ? ultimo : primero).focus(); }
    }}>
    <header><h2 id={`${id}t`}>{titulo}</h2>{descripcion && <p id={`${id}d`}>{descripcion}</p>}</header>
    <div className="cu">{children}</div>
    <footer>{pie}</footer>
  </dialog>;
}

function useEnvio() {
  const [ocupado, setOcupado] = useState(false), [error, setError] = useState(''), lock = useRef(false);
  async function enviar<T>(fn: () => Promise<T>): Promise<T | undefined> {
    if (lock.current) return undefined;
    lock.current = true; setOcupado(true); setError('');
    try { return await fn(); } catch (e) { setError(mensajeApi(e)); return undefined; } finally { lock.current = false; setOcupado(false); }
  }
  return { ocupado, error, setError, enviar };
}

const Error = ({ texto }: { texto: string }) => texto ? <p className="ar-nota error" role="alert">{texto}</p> : null;
const Efectos = ({ filas }: { filas: [string, string][] }) => <ul className="ar-efect">{filas.map(([a, b]) => <li key={a}><span>{a}</span><span>{b}</span></li>)}</ul>;
const SIN_CAMBIOS: [string, string][] = [['Cargos', 'Sin cambios'], ['Proyectos y obras', 'Sin cambios'], ['Permisos de usuarios', 'Sin cambios'], ['Auditoría', 'Se registra quién y cuándo']];

// ---------------------------------------------------------------- Flujo 2: asignar trabajadores en dos pasos
export function DlgAsignarTrabajadores({ area, onClose, onHecho }: { area: AreaFila; onClose: () => void; onHecho: (texto: string) => void }) {
  const [paso, setPaso] = useState<1 | 2>(1), [buscar, setBuscar] = useState(''), [alcance, setAlcance] = useState<'sin_area' | 'todos'>('sin_area');
  const [datos, setDatos] = useState<{ items: Candidato[]; sin_area: number; todos: number }>(), [elegidos, setElegidos] = useState<Map<number, Candidato>>(new Map());
  const { ocupado, error, setError, enviar } = useEnvio();
  useEffect(() => {
    let activo = true;
    const t = setTimeout(() => void candidatosTrabajadores(buscar.trim(), alcance).then(r => { if (activo) setDatos(r); }).catch(e => { if (activo) setError(mensajeApi(e)); }), 250);
    return () => { activo = false; clearTimeout(t); };
  }, [buscar, alcance, setError]);
  const lista = [...elegidos.values()], otraArea = lista.filter(c => c.area && c.area.id !== area.id).length;
  const alternar = (c: Candidato, si: boolean) => setElegidos(m => { const n = new Map(m); if (si) n.set(c.id, c); else n.delete(c.id); return n; });
  async function confirmar() {
    const r = await enviar(() => asignarTrabajadores(area.id, lista.map(c => c.id)));
    if (r) onHecho(`${r.asignados + r.movidos} trabajadores asignados${r.movidos ? ` (${r.movidos} cambiaron de área)` : ''}${r.sin_cambio ? `; ${r.sin_cambio} ya estaban en el área` : ''}. Cargos, proyectos y permisos sin cambios.`);
  }
  if (paso === 2) return <Dialogo variante="ang" titulo="Confirmar asignación" descripcion={`Paso 2 de 2 · ${area.nombre}`} ocupado={ocupado} onClose={onClose}
    pie={<><button type="button" className="btn" disabled={ocupado} onClick={() => setPaso(1)}>Volver</button><button type="button" className="btn btp" disabled={ocupado} onClick={() => void confirmar()}>{ocupado ? 'Asignando…' : `Asignar ${lista.length} trabajador${lista.length === 1 ? '' : 'es'}`}</button></>}>
    <Error texto={error} />
    <ul className="ar-pasos">{lista.map(c => <li key={c.id}><span className={`ar-ck ${c.area && c.area.id !== area.id ? 'at' : 'si'}`} aria-hidden="true">{c.area && c.area.id !== area.id ? '!' : '+'}</span>
      <div><strong>{c.nombre}</strong><small className="ar-cambio"><span>{c.area?.nombre ?? 'Sin área'}</span><span className="fl" aria-label="pasa a">→</span><span>{area.nombre}</span>{c.area && c.area.id !== area.id && <span className="ar-badge b-av">Cambia de área</span>}</small></div></li>)}</ul>
    <Efectos filas={SIN_CAMBIOS} />
  </Dialogo>;
  return <Dialogo titulo={`Asignar trabajadores a ${area.nombre}`} descripcion="Paso 1 de 2 · Elige a las personas. Nada se asigna automáticamente." onClose={onClose}
    pie={<><span className="izq" role="status">{lista.length} seleccionados{otraArea ? ` · ${otraArea} ya pertenece${otraArea === 1 ? '' : 'n'} a otra área` : ''}</span>
      <button type="button" className="btn" onClick={onClose}>Cancelar</button><button type="button" className="btn btp" disabled={!lista.length} onClick={() => setPaso(2)}>Revisar asignación</button></>}>
    <div className="ar-filtros dlg"><input className="ar-ctl ar-busq" type="search" maxLength={100} placeholder="Buscar por nombre, DNI o cargo" aria-label="Buscar trabajadores" value={buscar} onChange={e => setBuscar(e.target.value)} />
      <div className="ar-seg" role="group" aria-label="Mostrar"><button type="button" aria-pressed={alcance === 'sin_area'} onClick={() => setAlcance('sin_area')}>Sin área ({datos?.sin_area ?? '…'})</button><button type="button" aria-pressed={alcance === 'todos'} onClick={() => setAlcance('todos')}>Todos ({datos?.todos ?? '…'})</button></div></div>
    <Error texto={error} />
    <div className="ar-tsel"><table><caption className="vh">Trabajadores activos</caption><thead><tr><th><span className="vh">Elegir</span></th><th>Trabajador</th><th className="c-cargo">Cargo</th><th>Área actual</th><th className="c-ref">Texto anterior (referencia)</th></tr></thead><tbody>
      {datos?.items.map(c => <tr key={c.id} className={elegidos.has(c.id) ? 'on' : ''}>
        <td><label><input type="checkbox" className="ar-chk" checked={elegidos.has(c.id)} disabled={c.area?.id === area.id} onChange={e => alternar(c, e.target.checked)} aria-label={`Elegir a ${c.nombre}`} /></label></td>
        <td><strong>{c.nombre}</strong><small>{c.documento ? `Doc. ${c.documento}` : 'Sin documento'}</small>{c.texto_anterior && <span className="ar-ref-m">Texto anterior: «{c.texto_anterior}»</span>}</td>
        <td className="c-cargo">{c.cargo ?? '—'}</td><td>{c.area ? (c.area.id === area.id ? <span className="ar-badge b-pri">Ya en esta área</span> : c.area.nombre) : <span className="ar-badge b-av">Sin área</span>}</td>
        <td className="c-ref ref">{c.texto_anterior ? `«${c.texto_anterior}»` : '—'}</td></tr>)}
      {datos && !datos.items.length && <tr><td colSpan={5} className="mut">No hay trabajadores activos con ese criterio.</td></tr>}
      {!datos && <tr><td colSpan={5} className="mut">Cargando trabajadores…</td></tr>}
    </tbody></table></div>
    <p className="ar-nota">«Texto anterior» es el campo libre que tenía cada trabajador. Se muestra solo como ayuda: <strong>Kardex no asigna áreas por parecido de texto.</strong> Asignar un área no cambia cargo, proyectos ni permisos.</p>
  </Dialogo>;
}

// ---------------------------------------------------------------- Corrección A: reasignar los trabajadores antes de desactivar
export function DlgReasignar({ area, areas, trabajadores, onClose, onHecho }: { area: AreaFila; areas: AreaFila[]; trabajadores: TrabajadorArea[]; onClose: () => void; onHecho: (texto: string) => void }) {
  const activos = trabajadores.filter(t => t.activo && !t.responsable), responsable = trabajadores.find(t => t.activo && t.responsable);
  const destinos = areas.filter(a => a.activo && a.id !== area.id && a.sistema !== 'TECNICA');
  const [destino, setDestino] = useState(''), [ids, setIds] = useState<Set<number>>(new Set(activos.map(t => t.id)));
  const { ocupado, error, enviar } = useEnvio();
  async function confirmar() {
    const r = await enviar(() => asignarTrabajadores(Number(destino), [...ids]));
    if (r) onHecho(`${r.movidos + r.asignados} trabajadores reasignados a ${destinos.find(a => a.id === Number(destino))?.nombre}. Cargos, proyectos y permisos sin cambios.`);
  }
  return <Dialogo variante="ang" titulo={`Reasignar trabajadores de ${area.nombre}`} descripcion="Mueve a las personas activas a otra área antes de desactivar esta." ocupado={ocupado} onClose={onClose}
    pie={<><button type="button" className="btn" disabled={ocupado} onClick={onClose}>Cancelar</button><button type="button" className="btn btp" disabled={ocupado || !destino || !ids.size} onClick={() => void confirmar()}>{ocupado ? 'Reasignando…' : `Reasignar ${ids.size}`}</button></>}>
    <Error texto={error} />
    <div className="ar-campo"><label htmlFor="ar-destino">Área de destino *</label><select id="ar-destino" className="ar-ctl" value={destino} onChange={e => setDestino(e.target.value)}><option value="">Elige un área activa…</option>{destinos.map(a => <option key={a.id} value={a.id}>{a.nombre} · {a.codigo}</option>)}</select></div>
    <fieldset className="ar-sec" style={{ border: 0, padding: 0, margin: 0 }}><legend className="lb" style={{ fontWeight: 600, fontSize: 14, marginBottom: 4 }}>Trabajadores activos ({activos.length})</legend>
      <ul className="ar-personas">{activos.map(t => <li key={t.id}><input type="checkbox" className="ar-chk" id={`rs-${t.id}`} checked={ids.has(t.id)} onChange={e => setIds(s => { const n = new Set(s); if (e.target.checked) n.add(t.id); else n.delete(t.id); return n; })} />
        <label htmlFor={`rs-${t.id}`} className="q"><strong>{t.nombre}</strong><small>{t.cargo ?? 'Sin cargo'}</small></label></li>)}</ul></fieldset>
    {responsable && <p className="ar-nota aviso"><strong>{responsable.nombre}</strong> es el responsable del área: cambia primero el responsable desde Editar.</p>}
    <p className="ar-nota">Los trabajadores inactivos conservan esta área en su historial y no se mueven.</p>
  </Dialogo>;
}

// ---------------------------------------------------------------- Desactivación segura (el servidor vuelve a comprobar bajo bloqueo)
export function DlgDesactivar({ area, puedeReasignar, onClose, onHecho, onReasignar }: { area: AreaFila; puedeReasignar: boolean; onClose: () => void; onHecho: (texto: string) => void; onReasignar: () => void }) {
  const [r, setR] = useState<ResultadoComprobacion>(), [motivo, setMotivo] = useState('');
  const { ocupado, error, setError, enviar } = useEnvio();
  useEffect(() => { let a = true; void comprobarDesactivacion(area.id).then(x => { if (a) setR(x); }).catch(e => { if (a) setError(mensajeApi(e)); }); return () => { a = false; }; }, [area.id, setError]);
  const bloquea = r?.comprobaciones.filter(c => c.estado === 'BLOQUEA') ?? [];
  const TITULOS: Record<string, string> = { usuarios: 'Usuarios activos', trabajadores: 'Trabajadores activos', subareas: 'Subáreas activas', subunidades: 'Subunidades activas', pendientes: 'Requerimientos pendientes', historial: 'Historial', area_tecnica: 'Área técnica' };
  async function confirmar() {
    const x = await enviar(() => cambiarEstadoArea(area.id, false, motivo.trim()));
    if (x) onHecho(`${area.nombre} quedó inactiva. Su historial se conserva y deja de ofrecerse para nuevos registros.`);
  }
  return <Dialogo variante="ang" titulo={`Desactivar ${area.nombre}`} descripcion="Kardex comprueba las relaciones del área antes de cambiar su estado." ocupado={ocupado} onClose={onClose}
    pie={<>{puedeReasignar && bloquea.some(c => c.clave === 'trabajadores') && <button type="button" className="btn" onClick={onReasignar}>Reasignar trabajadores…</button>}
      <button type="button" className="btn" disabled={ocupado} onClick={onClose}>{r?.puede ? 'Cancelar' : 'Cerrar'}</button>
      <button type="button" className="btn btd" disabled={ocupado || !r?.puede || motivo.trim().length < 5} onClick={() => void confirmar()}>{ocupado ? 'Desactivando…' : 'Desactivar área'}</button></>}>
    {!r && !error && <p className="mut" role="status">Comprobando relaciones…</p>}
    {r && <ul className="ar-pasos">{r.comprobaciones.map(c => <li key={c.clave}><span className={`ar-ck ${c.estado === 'BLOQUEA' ? 'no' : 'si'}`} aria-hidden="true">{c.estado === 'BLOQUEA' ? '✕' : '✓'}</span>
      <div><strong>{TITULOS[c.clave] ?? c.clave}{c.clave !== 'historial' && c.clave !== 'area_tecnica' ? `: ${c.cantidad}` : ''}</strong><small>{c.estado === 'BLOQUEA' ? 'Bloquea. ' : ''}{c.texto}</small></div>
      <span className="vh">{c.estado === 'BLOQUEA' ? 'Bloquea' : 'Correcto'}</span></li>)}</ul>}
    {r && !r.puede && <p className="ar-nota error" role="alert"><strong>No se puede desactivar todavía.</strong> Resuelve {bloquea.length === 1 ? 'el punto marcado' : `los ${bloquea.length} puntos marcados`} con ✕.</p>}
    {r?.puede && <div className="ar-campo"><label htmlFor="ar-motivo">Motivo *</label><input id="ar-motivo" className="ar-ctl" maxLength={300} value={motivo} onChange={e => setMotivo(e.target.value)} aria-describedby="ar-motivo-a" /><small id="ar-motivo-a">Al menos 5 caracteres. Queda en auditoría.</small></div>}
    <Error texto={error} />
  </Dialogo>;
}

// ---------------------------------------------------------------- Cambiar el área de una cuenta (nunca la propia ni una de proveedor)
export function DlgUsuarioArea({ usuario, area, areas, onClose, onHecho }: { usuario: UsuarioArea; area: AreaFila; areas: AreaFila[]; onClose: () => void; onHecho: (texto: string) => void }) {
  const destinos = areas.filter(a => a.activo && a.id !== area.id && a.sistema !== 'TECNICA');
  const [destino, setDestino] = useState(''); const { ocupado, error, enviar } = useEnvio();
  async function confirmar() {
    const x = await enviar(() => cambiarAreaUsuario(usuario.id, Number(destino)));
    if (x) onHecho(`${usuario.nombre} ahora pertenece a ${destinos.find(a => a.id === Number(destino))?.nombre}. Rol, proyectos y permisos sin cambios.`);
  }
  return <Dialogo variante="ang" titulo={`Cambiar área de ${usuario.nombre}`} descripcion={`${usuario.username} · Rol ${usuario.rol}`} ocupado={ocupado} onClose={onClose}
    pie={<><button type="button" className="btn" disabled={ocupado} onClick={onClose}>Cancelar</button><button type="button" className="btn btp" disabled={ocupado || !destino} onClick={() => void confirmar()}>{ocupado ? 'Cambiando…' : 'Cambiar área'}</button></>}>
    <Error texto={error} />
    <div className="ar-campos"><div className="ar-campo"><span className="lb">Área actual</span><div>{area.nombre}</div></div>
      <div className="ar-campo"><label htmlFor="ar-nueva">Nueva área *</label><select id="ar-nueva" className="ar-ctl" value={destino} onChange={e => setDestino(e.target.value)}><option value="">Elige un área activa…</option>{destinos.map(a => <option key={a.id} value={a.id}>{a.nombre}</option>)}</select></div></div>
    <Efectos filas={[['Rol', `${usuario.rol} · sin cambios`], [`Proyectos (${usuario.proyectos})`, 'Sin cambios'], ['Permisos efectivos', 'Sin cambios'], ['Auditoría', 'Se registra quién y cuándo']]} />
    <p className="ar-nota">No puedes cambiar el área de tu propia cuenta. Las cuentas de proveedor permanecen en su área técnica.</p>
  </Dialogo>;
}

// ---------------------------------------------------------------- Flujo 3: configuración de requerimientos
export function DlgHabilitar({ area, onClose, onHecho }: { area: AreaFila; onClose: () => void; onHecho: (texto: string) => void }) {
  const [codigo, setCodigo] = useState(area.codigo.slice(0, 30)); const { ocupado, error, enviar } = useEnvio();
  async function confirmar() { if (await enviar(() => crearConfiguracion(area.id, codigo.trim().toUpperCase()))) onHecho('Requerimientos habilitados. Asocia ahora al menos un almacén para que el área aparezca al crear un requerimiento.'); }
  return <Dialogo variante="ang" titulo={`Habilitar requerimientos de ${area.nombre}`} descripcion="Crea la configuración de requerimientos de esta área." ocupado={ocupado} onClose={onClose}
    pie={<><button type="button" className="btn" disabled={ocupado} onClick={onClose}>Cancelar</button><button type="button" className="btn btp" disabled={ocupado || !/^[A-Za-z0-9][A-Za-z0-9_-]{0,29}$/.test(codigo.trim())} onClick={() => void confirmar()}>{ocupado ? 'Habilitando…' : 'Habilitar'}</button></>}>
    <Error texto={error} />
    <div className="ar-campo"><label htmlFor="ar-cfg">Código de la configuración *</label><input id="ar-cfg" className="ar-ctl" maxLength={30} value={codigo} onChange={e => setCodigo(e.target.value)} aria-describedby="ar-cfg-a" />
      <small id="ar-cfg-a">Es el código que se ve al registrar un requerimiento. Hasta 30 letras, números y guion.</small></div>
    <Efectos filas={[['Almacenes', 'Ninguno todavía: asócialos después'], ['Quién puede pedir', 'Igual que hoy: cualquier usuario con permiso para crear requerimientos'], ['Auditoría', 'Se registra quién y cuándo']]} />
  </Dialogo>;
}

export function DlgVincular({ area, onClose, onHecho }: { area: AreaFila; onClose: () => void; onHecho: (texto: string) => void }) {
  const [lista, setLista] = useState<ConfigSinArea[]>(), [elegida, setElegida] = useState<number>(); const { ocupado, error, setError, enviar } = useEnvio();
  useEffect(() => { let a = true; void configuracionesSinArea().then(x => { if (a) setLista(x); }).catch(e => { if (a) setError(mensajeApi(e)); }); return () => { a = false; }; }, [setError]);
  async function confirmar() { if (elegida && await enviar(() => vincularConfiguracion(area.id, elegida))) onHecho('Configuración vinculada. Almacenes, productos y requerimientos históricos se conservan tal cual.'); }
  return <Dialogo variante="ang" titulo={`Vincular configuración a ${area.nombre}`} descripcion="Configuraciones de requerimientos creadas antes que todavía no tienen área." ocupado={ocupado} onClose={onClose}
    pie={<><button type="button" className="btn" disabled={ocupado} onClick={onClose}>Cancelar</button><button type="button" className="btn btp" disabled={ocupado || !elegida} onClick={() => void confirmar()}>{ocupado ? 'Vinculando…' : 'Vincular'}</button></>}>
    <Error texto={error} />
    {!lista && !error && <p className="mut" role="status">Cargando configuraciones…</p>}
    {lista && !lista.length && <p className="ar-nota">No quedan configuraciones sin área.</p>}
    {lista && lista.length > 0 && <div role="radiogroup" aria-label="Configuración a vincular">{lista.map(c => <label key={c.id} className={`ar-radio ${elegida === c.id ? 'on' : ''}`}>
      <input type="radio" name="ar-vinc" checked={elegida === c.id} onChange={() => setElegida(c.id)} />
      <div><strong>{c.nombre} · {c.codigo}</strong><p>{c.almacenes_codigos.length ? c.almacenes_codigos.join(', ') : 'Sin almacenes activos'} · {c.total} requerimientos registrados · {c.habilitada ? 'habilitada' : 'deshabilitada'}</p></div></label>)}</div>}
    <Efectos filas={[['Almacenes y productos', 'Se conservan tal cual'], ['Requerimientos históricos', 'Sin cambios'], ['Quién puede pedir', 'Igual que hoy']]} />
    <p className="ar-nota">Kardex no propone el vínculo por parecido de nombres: eliges tú. Una configuración solo puede pertenecer a un área.</p>
  </Dialogo>;
}

export function DlgAlmacen({ area, configId, asociados, onClose, onHecho }: { area: AreaFila; configId: number; asociados: number[]; onClose: () => void; onHecho: (texto: string) => void }) {
  const [almacenes, setAlmacenes] = useState<Almacen[]>(), [almacen, setAlmacen] = useState(''), [abierto, setAbierto] = useState(false), [confirmo, setConfirmo] = useState(false);
  const { ocupado, error, setError, enviar } = useEnvio();
  useEffect(() => { let a = true; void listarAlmacenes().then(x => { if (a) setAlmacenes(x.filter(w => w.activo && !asociados.includes(w.id))); }).catch(e => { if (a) setError(mensajeApi(e)); }); return () => { a = false; }; }, [asociados, setError]);
  async function confirmar() {
    if (await enviar(() => asociarAlmacenArea(configId, Number(almacen), true, abierto)) !== undefined)
      onHecho(abierto ? 'Almacén asociado con todos los productos activos.' : 'Almacén asociado con una lista vacía: elige ahora los productos.');
  }
  return <Dialogo variante="ang" titulo={`Asociar almacén a ${area.nombre}`} descripcion="El área podrá pedir materiales a este almacén." ocupado={ocupado} onClose={onClose}
    pie={<><button type="button" className="btn" disabled={ocupado} onClick={onClose}>Cancelar</button><button type="button" className="btn btp" disabled={ocupado || !almacen || (abierto && !confirmo)} onClick={() => void confirmar()}>{ocupado ? 'Asociando…' : 'Asociar'}</button></>}>
    <Error texto={error} />
    <div className="ar-campo"><label htmlFor="ar-alm">Almacén *</label><select id="ar-alm" className="ar-ctl" value={almacen} onChange={e => setAlmacen(e.target.value)}><option value="">Elige un almacén…</option>{almacenes?.map(w => <option key={w.id} value={w.id}>{w.codigo} · {w.nombre}</option>)}</select><small>Solo almacenes activos que esta área todavía no tiene. Una asociación desactivada se reactiva desde su tarjeta.</small></div>
    <fieldset style={{ border: 0, padding: 0, margin: 0 }}><legend className="lb" style={{ fontWeight: 600, fontSize: 14 }}>Productos que se pueden pedir</legend>
      <label className={`ar-radio ${!abierto ? 'on' : ''}`} style={{ marginTop: 6 }}><input type="radio" name="ar-cat" checked={!abierto} onChange={() => setAbierto(false)} /><div><strong>Solo una lista</strong><p>Recomendado. Eliges los productos después.</p></div></label>
      <label className={`ar-radio ${abierto ? 'on' : ''}`}><input type="radio" name="ar-cat" checked={abierto} onChange={() => setAbierto(true)} /><div><strong>Todos los productos activos</strong><p>El área podrá pedir cualquier producto activo de ese almacén.</p></div></label></fieldset>
    {abierto && <label className="ar-ctrlfila"><input type="checkbox" className="ar-chk" checked={confirmo} onChange={e => setConfirmo(e.target.checked)} /><div><strong>Confirmo abrir el catálogo completo</strong><p>Se podrá pedir cualquier producto activo, no solo una lista.</p></div></label>}
    <p className="ar-nota">Asociar un almacén no da permiso para ver su stock ni para despachar.</p>
  </Dialogo>;
}

interface ProductoFila { id: number; codigo: string; descripcion: string }
export function DlgProductos({ area, configId, almacen, iniciales, onClose, onHecho }: { area: AreaFila; configId: number; almacen: { id: number; codigo: string }; iniciales: number[]; onClose: () => void; onHecho: (texto: string) => void }) {
  const [buscar, setBuscar] = useState(''), [pagina, setPagina] = useState(1), [datos, setDatos] = useState<{ items: ProductoFila[]; total: number }>(), [ids, setIds] = useState(new Set(iniciales));
  const { ocupado, error, setError, enviar } = useEnvio();
  useEffect(() => {
    let a = true; const t = setTimeout(() => void consultarProductosCompra(buscar.trim(), pagina).then(r => { if (a) setDatos(r); }).catch(e => { if (a) setError(mensajeApi(e)); }), 250);
    return () => { a = false; clearTimeout(t); };
  }, [buscar, pagina, setError]);
  const paginas = Math.max(1, Math.ceil((datos?.total ?? 0) / 50));
  async function guardar() { if (await enviar(() => fijarProductosArea(configId, almacen.id, [...ids])) !== undefined) onHecho(`Lista de ${almacen.codigo} guardada: ${ids.size} productos.`); }
  return <Dialogo titulo={`Productos que ${area.nombre} puede pedir`} descripcion={`Almacén ${almacen.codigo}. Una lista vacía no autoriza ningún producto.`} ocupado={ocupado} onClose={onClose}
    pie={<><span className="izq" role="status">{ids.size} seleccionados</span><button type="button" className="btn" disabled={ocupado} onClick={onClose}>Cancelar</button><button type="button" className="btn btp" disabled={ocupado} onClick={() => void guardar()}>{ocupado ? 'Guardando…' : 'Guardar lista'}</button></>}>
    <Error texto={error} />
    <input className="ar-ctl ar-busq" type="search" maxLength={100} placeholder="Buscar producto por código o descripción" aria-label="Buscar producto" value={buscar} onChange={e => { setPagina(1); setBuscar(e.target.value); }} />
    <div className="ar-productos" role="group" aria-label="Productos permitidos">{datos?.items.map(p => <label key={p.id}><input type="checkbox" className="ar-chk" checked={ids.has(p.id)} onChange={e => setIds(s => { const n = new Set(s); if (e.target.checked) n.add(p.id); else n.delete(p.id); return n; })} /> {p.codigo} · {p.descripcion}</label>)}
      {datos && !datos.items.length && <p className="mut">Sin productos.</p>}</div>
    <div className="ar-cambio"><button type="button" className="btn peq" disabled={pagina <= 1} onClick={() => setPagina(p => p - 1)}>Anterior</button><span className="mut">Página {pagina} de {paginas}</span><button type="button" className="btn peq" disabled={pagina >= paginas} onClick={() => setPagina(p => p + 1)}>Siguiente</button></div>
  </Dialogo>;
}

// ---------------------------------------------------------------- Flujo 4: permisos efectivos (solo lectura, calculados por el motor actual)
const CATALOGO = new Map<string, { area: string; proceso: string; nombre: string }>(responsibilities.flatMap(r => r.operaciones.map(o => [o.codigo, { area: r.area, proceso: r.proceso, nombre: o.nombre }] as const)));
const permisos = (n: number) => `${n} ${n === 1 ? 'permiso' : 'permisos'}`;
const ROLES: Record<string, string> = { ADMIN: 'Administrador', ALMACEN: 'Almacén', HSE: 'HSE', CONTABILIDAD: 'Contabilidad', CONSULTA: 'Consulta', PROVEEDOR: 'Proveedor' };
export function DlgPermisosEfectivos({ usuarioId, onClose }: { usuarioId: number; onClose: () => void }) {
  const [d, setD] = useState<PermisosEfectivos>(), [error, setError] = useState('');
  useEffect(() => { let a = true; void permisosEfectivos(usuarioId).then(x => { if (a) setD(x); }).catch(e => { if (a) setError(mensajeApi(e)); }); return () => { a = false; }; }, [usuarioId]);
  const grupos = useMemo(() => {
    const m = new Map<string, Map<string, PermisosEfectivos['permisos']>>();
    for (const p of d?.permisos ?? []) {
      const c = CATALOGO.get(p.codigo), area = c?.area ?? 'Otros permisos del sistema', proceso = c?.proceso ?? p.codigo.split('.')[0];
      const g = m.get(area) ?? new Map(); g.set(proceso, [...(g.get(proceso) ?? []), p]); m.set(area, g);
    }
    return [...m.entries()];
  }, [d]);
  const personales = d?.permisos.filter(p => p.fuentes.includes('PERSONAL')) ?? [], restringidos = d?.permisos.filter(p => p.alcances.length && !p.toda_la_empresa) ?? [];
  const rol = d ? ROLES[d.usuario.rol] ?? d.usuario.rol : '';
  return <Dialogo variante="der" titulo={d ? `Permisos efectivos · ${d.usuario.nombre}` : 'Permisos efectivos'}
    descripcion={d ? `${d.usuario.username} · ${d.usuario.area?.nombre ?? 'sin área'} · Solo lectura: lo calcula el motor de permisos actual.` : 'Solo lectura.'} onClose={onClose}
    pie={<><span className="izq">Para cambiar el acceso: Administración → Usuarios (rol) o Roles y permisos.</span><button type="button" className="btn" data-foco onClick={onClose}>Cerrar</button></>}>
    <Error texto={error} />
    {!d && !error && <p className="mut" role="status">Calculando permisos…</p>}
    {d && <>
      {d.bloqueo && <p className="ar-nota error" role="alert"><strong>Esta cuenta no puede operar ahora</strong> ({d.bloqueo}). El motor deniega todos sus permisos mientras dure el bloqueo.</p>}
      <div className="ar-resumen"><div><b>{d.por_rol}</b><span>Permisos del rol {rol}</span></div><div><b>{d.personales}</b><span>Concesiones personales</span></div><div><b>{d.proyectos.length}</b><span>Proyectos</span></div><div><b>{d.aprobaciones.length}</b><span>Aprobaciones</span></div></div>
      <section className="ar-sec" aria-labelledby="pe-o"><h3 id="pe-o">De dónde viene el acceso</h3><div className="ar-origen">
        <span className="ar-badge b-pri">Rol</span><span>{rol}</span><span className="x">{permisos(d.por_rol)}</span>
        <span className="ar-badge b-av">Personal</span><span>{personales.length ? personales.slice(0, 3).map(p => CATALOGO.get(p.codigo)?.nombre ?? p.codigo).join(', ') + (personales.length > 3 ? '…' : '') : 'Ninguna'}</span><span className="x">{permisos(personales.length)}</span>
        <span className="ar-badge b-neu">Área</span><span>{d.usuario.area?.nombre ?? '—'}</span><span className="x">{d.permisos_por_area} permisos: las áreas no otorgan permisos</span></div></section>
      <section className="ar-sec" aria-labelledby="pe-d"><h3 id="pe-d">Sobre qué datos</h3><ul className="ar-efect">
        <li><span>Proyectos y obras</span><span>{d.proyectos.length ? d.proyectos.join(' · ') : 'Ninguno asignado'}</span></li>
        {restringidos.slice(0, 6).map(p => <li key={p.codigo}><span>{CATALOGO.get(p.codigo)?.nombre ?? p.codigo}</span><span>Solo {p.alcances.join(', ')}</span></li>)}
        <li><span>Requerimientos a nombre de áreas</span><span>Las áreas abiertas; en las de «solo usuarios de esta área», la propia o con excepción</span></li></ul></section>
      <section className="ar-sec" aria-labelledby="pe-a"><h3 id="pe-a">Qué puede aprobar</h3><ul className="ar-efect">
        {d.aprobaciones.length ? d.aprobaciones.map(c => <li key={c}><span>{CATALOGO.get(c)?.nombre ?? c}</span><span>Sí</span></li>) : <li><span>Órdenes de compra y pagos</span><span>No</span></li>}
        <li><span>Salidas según la política de aprobación</span><span>Quien prepara no aprueba</span></li></ul></section>
      <section className="ar-sec" aria-labelledby="pe-m"><h3 id="pe-m">Qué puede hacer, por proceso</h3><div className="ar-tsel"><table className="ar-tef"><caption className="vh">Permisos efectivos por proceso</caption>
        <thead><tr><th>Proceso</th><th>Acciones</th><th>Origen</th></tr></thead><tbody>
        {grupos.map(([area, procesos]) => [<tr key={area} className="grupo"><td colSpan={3}>{area}</td></tr>, ...[...procesos.entries()].map(([proceso, ps]) => <tr key={area + proceso}>
          <td>{proceso}</td><td><span className="ar-acciones">{ps.map(p => <span key={p.codigo} className={`ar-acc ${p.toda_la_empresa ? '' : 'per'}`} title={`${p.codigo}${p.alcances.length ? ' · ' + p.alcances.join(', ') : ''}`}>{CATALOGO.get(p.codigo)?.nombre ?? p.descripcion}{!p.toda_la_empresa && p.alcances.length ? ` · solo ${p.alcances.join(', ')}` : ''}</span>)}</span></td>
          <td className="mut peq-t">{[...new Set(ps.flatMap(p => p.fuentes))].map(f => f === 'ROL' ? `Rol ${rol}` : 'Concesión personal').join(' + ')}</td></tr>)])}
      </tbody></table></div><p className="mut peq-t" style={{ marginTop: 6 }}>Se listan solo los permisos concedidos. Pertenecer a un área no suma ninguno.</p></section>
    </>}
  </Dialogo>;
}

// ---------------------------------------------------------------- Indicadores: listas de solo lectura
export function DlgSinArea({ onClose }: { onClose: () => void }) {
  const [d, setD] = useState<Candidato[]>(), [error, setError] = useState('');
  useEffect(() => { let a = true; void candidatosTrabajadores('', 'sin_area').then(x => { if (a) setD(x.items); }).catch(e => { if (a) setError(mensajeApi(e)); }); return () => { a = false; }; }, []);
  return <Dialogo variante="ang" titulo="Trabajadores activos sin área" descripcion="Asígnalos desde la pestaña Personas de cada área. Kardex no los asigna solo." onClose={onClose}
    pie={<button type="button" className="btn" data-foco onClick={onClose}>Cerrar</button>}>
    <Error texto={error} />
    {d && <ul className="ar-personas">{d.map(c => <li key={c.id}><span className="ar-av" aria-hidden="true">{iniciales(c.nombre)}</span><div className="q"><strong>{c.nombre}</strong><small>{c.cargo ?? 'Sin cargo'}{c.texto_anterior ? ` · texto anterior «${c.texto_anterior}»` : ''}</small></div></li>)}
      {!d.length && <li className="mut">Todos los trabajadores activos tienen área.</li>}</ul>}
  </Dialogo>;
}

export function DlgConfigsSinArea({ onClose }: { onClose: () => void }) {
  const [d, setD] = useState<ConfigSinArea[]>(), [error, setError] = useState('');
  useEffect(() => { let a = true; void configuracionesSinArea().then(x => { if (a) setD(x); }).catch(e => { if (a) setError(mensajeApi(e)); }); return () => { a = false; }; }, []);
  return <Dialogo variante="ang" titulo="Configuraciones de requerimientos sin área" descripcion="Vincúlalas desde la pestaña Requerimientos del área que corresponda." onClose={onClose}
    pie={<button type="button" className="btn" data-foco onClick={onClose}>Cerrar</button>}>
    <Error texto={error} />
    {d && <ul className="ar-efect">{d.map(c => <li key={c.id}><span><strong>{c.codigo}</strong> · {c.nombre}</span><span>{c.total} requerimientos · {c.habilitada ? 'habilitada' : 'deshabilitada'}</span></li>)}{!d.length && <li><span>Ninguna</span><span>—</span></li>}</ul>}
  </Dialogo>;
}

export function DlgConfirmar({ titulo, cuerpo, etiqueta, peligro = false, accion, onClose, onHecho }: { titulo: string; cuerpo: ReactNode; etiqueta: string; peligro?: boolean; accion: () => Promise<unknown>; onClose: () => void; onHecho: () => void }) {
  const { ocupado, error, enviar } = useEnvio();
  return <Dialogo variante="ang" titulo={titulo} ocupado={ocupado} onClose={onClose}
    pie={<><button type="button" className="btn" disabled={ocupado} data-foco onClick={onClose}>Cancelar</button><button type="button" className={`btn ${peligro ? 'btd' : 'btp'}`} disabled={ocupado} onClick={() => void enviar(accion).then(r => { if (r !== undefined) onHecho(); })}>{ocupado ? 'Procesando…' : etiqueta}</button></>}>
    {cuerpo}<Error texto={error} />
  </Dialogo>;
}

// ---------------------------------------------------------------- UAT-010B: cambios con motivo obligatorio (queda en auditoría)
export function DlgMotivo({ titulo, cuerpo, etiqueta, peligro = false, accion, onClose, onHecho }: { titulo: string; cuerpo: ReactNode; etiqueta: string; peligro?: boolean; accion: (motivo: string) => Promise<unknown>; onClose: () => void; onHecho: () => void }) {
  const [motivo, setMotivo] = useState(''); const { ocupado, error, enviar } = useEnvio(), valido = motivo.trim().length >= 5;
  return <Dialogo variante="ang" titulo={titulo} ocupado={ocupado} onClose={onClose}
    pie={<><button type="button" className="btn" disabled={ocupado} onClick={onClose}>Cancelar</button><button type="button" className={`btn ${peligro ? 'btd' : 'btp'}`} disabled={ocupado || !valido} onClick={() => void enviar(() => accion(motivo.trim())).then(r => { if (r !== undefined) onHecho(); })}>{ocupado ? 'Procesando…' : etiqueta}</button></>}>
    {cuerpo}
    <div className="ar-campo"><label htmlFor="ar-mot">Motivo *</label><input id="ar-mot" className="ar-ctl" maxLength={300} value={motivo} onChange={e => setMotivo(e.target.value)} aria-describedby="ar-mot-a" /><small id="ar-mot-a">Al menos 5 caracteres. Queda en auditoría.</small></div>
    <Error texto={error} />
  </Dialogo>;
}

// Excepción explícita: una persona de otra área podrá pedir a nombre de esta (o de todas). Sigue necesitando permiso para crear requerimientos.
export function DlgExcepcion({ area, onClose, onHecho }: { area: AreaFila; onClose: () => void; onHecho: (texto: string) => void }) {
  const [lista, setLista] = useState<CandidatoExcepcion[]>(), [buscar, setBuscar] = useState(''), [elegido, setElegido] = useState<number>(), [empresa, setEmpresa] = useState(false), [motivo, setMotivo] = useState('');
  const { ocupado, error, setError, enviar } = useEnvio();
  useEffect(() => { let a = true; void candidatosExcepcion(area.id).then(x => { if (a) setLista(x); }).catch(e => { if (a) setError(mensajeApi(e)); }); return () => { a = false; }; }, [area.id, setError]);
  const termino = buscar.trim().toLowerCase(), visibles = (lista ?? []).filter(u => !termino || `${u.nombre} ${u.username}`.toLowerCase().includes(termino));
  const persona = lista?.find(u => u.id === elegido);
  async function confirmar() { if (elegido && await enviar(() => otorgarExcepcion(area.id, elegido, empresa, motivo.trim()))) onHecho(`${persona?.nombre} podrá pedir a nombre de ${empresa ? 'cualquier área restringida' : area.nombre}.`); }
  return <Dialogo variante="ang" titulo={`Excepción para pedir a nombre de ${area.nombre}`} descripcion="Para personas de otras áreas. Quienes pertenecen al área no la necesitan." ocupado={ocupado} onClose={onClose}
    pie={<><button type="button" className="btn" disabled={ocupado} onClick={onClose}>Cancelar</button><button type="button" className="btn btp" disabled={ocupado || !elegido || motivo.trim().length < 5} onClick={() => void confirmar()}>{ocupado ? 'Otorgando…' : 'Otorgar excepción'}</button></>}>
    <Error texto={error} />
    <input className="ar-ctl ar-busq" type="search" maxLength={100} placeholder="Buscar por nombre o usuario" aria-label="Buscar usuario" value={buscar} onChange={e => setBuscar(e.target.value)} />
    {!lista && !error && <p className="mut" role="status">Cargando usuarios…</p>}
    {lista && <div role="radiogroup" aria-label="Usuario" className="ar-candidatos">{visibles.map(u => <label key={u.id} className={`ar-radio ${elegido === u.id ? 'on' : ''}`}>
      <input type="radio" name="ar-exc" checked={elegido === u.id} onChange={() => setElegido(u.id)} />
      <div><strong>{u.nombre}</strong><p>{u.username} · Rol {ROLES[u.rol] ?? u.rol} · {u.area ?? 'sin área'}{u.excepcion ? ` · ya tiene excepción ${u.excepcion === 'EMPRESA' ? 'para toda la empresa' : 'para esta área'}` : ''}</p></div></label>)}
      {!visibles.length && <p className="mut" role="status">Sin usuarios que coincidan.</p>}</div>}
    {persona && !visibles.some(u => u.id === persona.id) && <p className="ar-nota" role="status">Seleccionado: <strong>{persona.nombre}</strong> ({persona.username}). Borra la búsqueda para verlo en la lista.</p>}
    <fieldset style={{ border: 0, padding: 0, margin: 0 }}><legend className="lb" style={{ fontWeight: 600, fontSize: 14 }}>Alcance</legend>
      <label className={`ar-radio ${!empresa ? 'on' : ''}`}><input type="radio" name="ar-exc-al" checked={!empresa} onChange={() => setEmpresa(false)} /><div><strong>Solo esta área</strong><p>Recomendado.</p></div></label>
      <label className={`ar-radio ${empresa ? 'on' : ''}`}><input type="radio" name="ar-exc-al" checked={empresa} onChange={() => setEmpresa(true)} /><div><strong>Todas las áreas restringidas de la empresa</strong><p>Para quien compra o pide en nombre de varias áreas.</p></div></label></fieldset>
    <div className="ar-campo"><label htmlFor="ar-exc-m">Motivo *</label><input id="ar-exc-m" className="ar-ctl" maxLength={300} value={motivo} onChange={e => setMotivo(e.target.value)} aria-describedby="ar-exc-ma" /><small id="ar-exc-ma">Al menos 5 caracteres. Queda en auditoría.</small></div>
    <Efectos filas={[['Rol y proyectos', 'Sin cambios'], ['Crear requerimientos', 'Sigue exigiendo su permiso actual'], ['Área de la persona', 'Sin cambios'], ['Auditoría', 'Se registra quién, cuándo y por qué']]} />
    <p className="ar-nota">No puedes otorgarte una excepción a ti mismo. Se revoca desde la misma pestaña.</p>
  </Dialogo>;
}

export function iniciales(nombre: string) { return nombre.split(/\s+/).filter(Boolean).slice(0, 2).map(s => s[0]).join('').toUpperCase(); }
