import { useEffect, useRef, useState } from 'react';
import { asociarAlmacenArea, crearArea, editarArea, fijarProductosArea, listarAreas, puedeGestionarAreas } from '../api/areasRequerimiento';
import type { AreaRequerimiento, AreaAlmacen } from '../api/areasRequerimiento';
import { listarAlmacenes } from '../api/almacenes';
import type { Almacen } from '../api/almacenes';
import { mensajeApi } from '../api/client';
import { consultarProductosCompra } from '../api/compras';
import { ErpPagination } from '../components/erp/ErpDataTable';
import { ErpField, ErpFormActions, ErpFormSection } from '../components/erp/ErpForm';
import { ErpPageHeader, ErpState, ErpStatusBadge } from '../components/erp/ErpFeedback';
import { useErpConfirmation } from '../components/erp/useErpConfirmation';
import './MaestrosAlmacenesPage.css';

interface ProductoFila { id: number; codigo: string; descripcion: string }

export function MaestrosAreasRequerimientoPage() {
  const [areas, setAreas] = useState<AreaRequerimiento[]>([]), [almacenes, setAlmacenes] = useState<Almacen[]>([]), [productos, setProductos] = useState<ProductoFila[]>([]);
  const [permitido, setPermitido] = useState<boolean>(), [loading, setLoading] = useState(true), [busy, setBusy] = useState(false), [version, setVersion] = useState(0);
  const [error, setError] = useState(''), [aviso, setAviso] = useState('');
  const [nueva, setNueva] = useState<{ codigo: string; nombre: string } | null>(null), [asociando, setAsociando] = useState<{ area: number; almacen: string }>();
  const [lista, setLista] = useState<{ area: AreaRequerimiento; asoc: AreaAlmacen; ids: Set<number>; buscar: string } | null>(null);
  const [page, setPage] = useState(1), [total, setTotal] = useState(0), [buscandoProductos, setBuscandoProductos] = useState(false);
  const lock = useRef(false), { request, dialog } = useErpConfirmation();
  useEffect(() => {
    let active = true;
    void puedeGestionarAreas().then(async ok => {
      if (active) setPermitido(ok);
      if (!ok) return;
      const [a, b] = await Promise.all([listarAreas(), listarAlmacenes()]);
      if (active) { setAreas(a); setAlmacenes(b.filter(x => x.activo)); }
    }).catch(e => { if (active) setError(mensajeApi(e)); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [version]);
  const buscarLista = lista?.buscar.trim();
  useEffect(() => {
    if (buscarLista === undefined) return;
    let active = true;
    setBuscandoProductos(true); setProductos([]);
    const espera = setTimeout(() => void consultarProductosCompra(buscarLista, page).then(r => { if (active) { setProductos(r.items); setTotal(r.total); } }).catch(e => { if (active) setError(mensajeApi(e)); }).finally(() => { if (active) setBuscandoProductos(false); }), 300);
    return () => { active = false; clearTimeout(espera); };
  }, [buscarLista, page]);
  async function ejecutar(accion: () => Promise<unknown>, mensaje: string) {
    if (lock.current) return;
    lock.current = true; setBusy(true); setError(''); setAviso('');
    try { await accion(); setAviso(mensaje); setVersion(v => v + 1); return true; } catch (e) { setError(mensajeApi(e)); return false; } finally { lock.current = false; setBusy(false); }
  }
  async function cambiarCatalogo(area: AreaRequerimiento, asoc: AreaAlmacen) {
    if (!asoc.catalogo_abierto && !await request({ title: 'Abrir catálogo', confirmLabel: 'Abrir catálogo', destructive: true, body: <><p>{area.nombre} · {asoc.codigo}</p><p>Se podrán pedir todos los productos activos, no solo los de la lista. La lista se conserva.</p></> })) return;
    await ejecutar(() => asociarAlmacenArea(area.id, asoc.almacen_id, asoc.activo, !asoc.catalogo_abierto), asoc.catalogo_abierto ? 'Catálogo restringido a la lista.' : 'Catálogo abierto.');
  }
  async function cambiarAsociacion(area: AreaRequerimiento, asoc: AreaAlmacen) {
    if (asoc.activo && !await request({ title: 'Desactivar asociación', confirmLabel: 'Desactivar', destructive: true, body: <><p>{area.nombre} · {asoc.codigo}</p><p>No se podrán crear requerimientos nuevos para este almacén desde esta área. Los requerimientos existentes se conservan.</p></> })) return;
    await ejecutar(() => asociarAlmacenArea(area.id, asoc.almacen_id, !asoc.activo, asoc.catalogo_abierto), asoc.activo ? 'Asociación desactivada.' : 'Asociación activada.');
  }
  const visibles = lista ? productos : [];
  return <div className="erp-page almacenes-page">
    <ErpPageHeader level={1} title="Áreas de requerimiento" module="Maestros" description="Define qué áreas piden a qué almacén y qué productos pueden pedir." actions={permitido && <button className="erp-button erp-button-primary" disabled={busy || loading} onClick={() => setNueva({ codigo: '', nombre: '' })}>Nueva área</button>} />
    {dialog}
    {loading && <ErpState kind="loading" title="Cargando áreas…" />}
    {permitido === false && <ErpState kind="error" title="Sin acceso" description="Solo un administrador autorizado configura las áreas de requerimiento." />}
    {error && <ErpState kind="error" title="Revisa la operación" description={error} />}{aviso && <p role="status">{aviso}</p>}
    {nueva && <form onSubmit={e => { e.preventDefault(); void ejecutar(() => crearArea(nueva.codigo, nueva.nombre), 'Área creada.').then(ok => { if (ok) setNueva(null); }); }}><ErpFormSection title="Nueva área"><fieldset disabled={busy} className="almacenes-form">
      <ErpField label="Código" required><input required maxLength={30} pattern="[A-Za-z0-9][A-Za-z0-9_-]*" value={nueva.codigo} onChange={e => setNueva({ ...nueva, codigo: e.target.value })} /></ErpField>
      <ErpField label="Nombre" required><input required minLength={2} maxLength={120} value={nueva.nombre} onChange={e => setNueva({ ...nueva, nombre: e.target.value })} /></ErpField>
      <ErpFormActions><button type="submit" className="erp-button erp-button-primary">Guardar área</button><button type="button" className="erp-button" onClick={() => setNueva(null)}>Cancelar</button></ErpFormActions>
    </fieldset></ErpFormSection></form>}
    {lista && <form onSubmit={e => { e.preventDefault(); void ejecutar(() => fijarProductosArea(lista.area.id, lista.asoc.almacen_id, [...lista.ids]), 'Lista de productos guardada.').then(ok => { if (ok) setLista(null); }); }}><ErpFormSection title={`Productos permitidos: ${lista.area.nombre} · ${lista.asoc.codigo}`}><fieldset disabled={busy} className="almacenes-form">
      <ErpField label="Buscar producto"><input type="search" maxLength={100} value={lista.buscar} onChange={e => { setPage(1); setLista({ ...lista, buscar: e.target.value }); }} /></ErpField>
      <div role="group" aria-label="Productos permitidos">{visibles.map(p => <label key={p.id}><input type="checkbox" checked={lista.ids.has(p.id)} onChange={e => { const ids = new Set(lista.ids); if (e.target.checked) ids.add(p.id); else ids.delete(p.id); setLista({ ...lista, ids }); }} /> {p.codigo} · {p.descripcion}</label>)}{!visibles.length && <p>Sin productos.</p>}</div>
      <ErpPagination page={page} pages={Math.ceil(total / 50)} total={total} disabled={busy || buscandoProductos} onChange={setPage} />
      <p role="status">{lista.ids.size} seleccionados</p>
      <ErpFormActions><button type="submit" className="erp-button erp-button-primary">Guardar lista</button><button type="button" className="erp-button" onClick={() => setLista(null)}>Cancelar</button></ErpFormActions>
    </fieldset></ErpFormSection></form>}
    {permitido && !loading && !error && !areas.length && <ErpState kind="empty" title="Aún no hay áreas" description="Crea un área para poder registrar requerimientos." />}
    {permitido && areas.map(area => <ErpFormSection key={area.id} title={`${area.nombre} (${area.codigo})`}>
      <p><ErpStatusBadge tone={area.habilitada ? 'success' : 'neutral'}>{area.habilitada ? 'HABILITADA' : 'DESHABILITADA'}</ErpStatusBadge>{' '}<button className="erp-button" disabled={busy} onClick={() => void ejecutar(() => editarArea(area.id, area.nombre, !area.habilitada), 'Área actualizada.')}>{area.habilitada ? 'Deshabilitar' : 'Habilitar'}</button></p>
      {!area.almacenes.length && <p>Sin almacenes asociados: esta área no aparece al crear requerimientos.</p>}
      {area.almacenes.map(a => <div key={a.almacen_id} className="almacenes-acciones" role="group" aria-label={`${area.codigo} ${a.codigo}`}>
        <strong>{a.codigo}</strong> <span>{a.nombre}</span>{' '}<ErpStatusBadge tone={a.activo ? 'success' : 'neutral'}>{a.activo ? 'ACTIVA' : 'INACTIVA'}</ErpStatusBadge>{' '}<span>{a.catalogo_abierto ? 'Todos los productos activos' : `Lista: ${a.producto_ids.length} productos`}</span>
        <button className="erp-button" disabled={busy} onClick={() => void cambiarCatalogo(area, a)}>{a.catalogo_abierto ? 'Restringir a lista' : 'Abrir catálogo'}</button>
        {!a.catalogo_abierto && <button className="erp-button" disabled={busy} onClick={() => setLista({ area, asoc: a, ids: new Set(a.producto_ids), buscar: '' })}>Elegir productos</button>}
        <button className="erp-button" disabled={busy} onClick={() => void cambiarAsociacion(area, a)}>{a.activo ? 'Desactivar' : 'Activar'}</button>
      </div>)}
      <div className="erp-filter-bar almacenes-filtros"><label>Asociar almacén<select className="erp-select" value={asociando?.area === area.id ? asociando.almacen : ''} onChange={e => setAsociando({ area: area.id, almacen: e.target.value })}><option value="">Elige un almacén</option>{almacenes.filter(x => !area.almacenes.some(a => a.almacen_id === x.id)).map(x => <option key={x.id} value={x.id}>{x.codigo} · {x.nombre}</option>)}</select></label>
        <button className="erp-button" disabled={busy || asociando?.area !== area.id || !asociando.almacen} onClick={() => void ejecutar(() => asociarAlmacenArea(area.id, Number(asociando!.almacen), true, false), 'Almacén asociado con catálogo restringido.').then(() => setAsociando(undefined))}>Asociar</button></div>
    </ErpFormSection>)}
  </div>;
}
