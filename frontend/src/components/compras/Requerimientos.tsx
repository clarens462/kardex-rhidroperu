import { useCallback, useEffect, useId, useRef, useState } from 'react';
import { enviarRequerimiento, obtenerRequerimiento, obtenerRequerimientos } from '../../api/requerimientos';
import { mensajeApi } from '../../api/client';
import type { Requerimiento } from '../../types/requerimiento';
import { ErpField } from '../erp/ErpForm';
import { ErpDataTable, ErpPagination } from '../erp/ErpDataTable';
import { ErpPageHeader, ErpState, ErpStatusBadge } from '../erp/ErpFeedback';
import { IconCerrar, IconFiltrar } from '../../ui/iconBank';
import { NuevoRequerimiento } from './NuevoRequerimiento';
import { formatearCantidad } from '../../utils/cantidades';
import './Requerimientos.css';

function DetalleRequerimiento({ id, trigger, onClose, onChanged }: { id: number; trigger: HTMLButtonElement; onClose: () => void; onChanged: () => Promise<void> }) {
  const dialog = useRef<HTMLDialogElement>(null), close = useRef<HTMLButtonElement>(null), back = useRef<HTMLButtonElement>(null), review = useRef<HTMLButtonElement>(null);
  const errorRef = useRef<HTMLDivElement>(null), heading = useRef<HTMLHeadingElement>(null);
  const titleId = useId(), lock = useRef(false);
  const [detail, setDetail] = useState<Requerimiento | null>(null);
  const [loading, setLoading] = useState(true), [sending, setSending] = useState(false), [confirming, setConfirming] = useState(false);
  const [comment, setComment] = useState(''), [error, setError] = useState(''), [notice, setNotice] = useState(''), [retry, setRetry] = useState(0);
  useEffect(() => {
    const element = dialog.current, position = { x: window.scrollX, y: window.scrollY };
    element?.showModal(); close.current?.focus({ preventScroll: true });
    return () => { element?.close(); const target = trigger.isConnected ? trigger : document.querySelector<HTMLInputElement>('.req-list input[type=search]'); target?.focus({ preventScroll: true }); window.scrollTo(position.x, position.y); };
  }, [trigger]);
  useEffect(() => {
    let active = true;
    obtenerRequerimiento(id).then((data: Requerimiento) => { if (active) setDetail(data); })
      .catch(e => { if (active) setError(mensajeApi(e)); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [id, retry]);
  useEffect(() => { if (error) errorRef.current?.focus(); }, [error]);
  useEffect(() => { if (confirming) back.current?.focus({ preventScroll: true }); }, [confirming]);
  async function send() {
    if (!detail || detail.estado_actual !== 'BORRADOR' || lock.current || !confirming) return;
    lock.current = true; setSending(true); setError('');
    try {
      const result: Requerimiento = await enviarRequerimiento(detail.id, comment.trim());
      setDetail(result); setConfirming(false); setNotice(`Envío registrado. Estado: ${result.estado_actual}.`); setComment('');
      await onChanged(); heading.current?.focus({ preventScroll: true });
    } catch (e) { setError(mensajeApi(e)); }
    finally { lock.current = false; setSending(false); }
  }
  return <dialog ref={dialog} className="erp-dialog req-dialog" aria-labelledby={titleId} aria-busy={sending} onCancel={e => { e.preventDefault(); if (!lock.current) onClose(); }}>
    <header className="erp-dialog-header"><h2 ref={heading} tabIndex={-1} id={titleId}>{confirming ? 'Confirmar envío a Compras' : detail?.codigo || 'Detalle del requerimiento'}</h2><button ref={close} type="button" className="erp-button" aria-label="Cerrar detalle del requerimiento" disabled={sending} onClick={() => { if (!lock.current) onClose(); }}><IconCerrar size={18} aria-hidden="true" /></button></header>
    <div className="erp-dialog-body">
      {loading ? <ErpState kind="loading" title="Cargando requerimiento…" /> : detail && <>
        <dl className="req-detail-data"><div><dt>Requerimiento / fecha</dt><dd>{detail.codigo} · {detail.fecha}</dd></div><div><dt>Estado</dt><dd><ErpStatusBadge tone={detail.estado_actual === 'ENVIADO' ? 'success' : 'neutral'}>{detail.estado_actual}</ErpStatusBadge></dd></div><div><dt>Área / almacén</dt><dd>{detail.area_nombre} / {detail.almacen_nombre}</dd></div><div><dt>Proyecto</dt><dd>{detail.proyecto_nombre || 'Sin proyecto'}</dd></div><div><dt>Observación</dt><dd>{detail.observacion || 'Sin observaciones'}</dd></div></dl>
        <ErpDataTable rows={detail.detalles ?? []} rowKey={item => item.id} caption="Productos del requerimiento" columns={[
          { key: 'producto', label: 'Producto', render: item => <><strong>{item.producto_codigo}</strong><span>{item.descripcion_snapshot}</span></> },
          { key: 'unidad', label: 'Unidad', render: item => item.unidad_snapshot }, { key: 'cantidad', label: 'Cantidad', render: item => formatearCantidad(item.cantidad) },
        ]} />
        {confirming ? <section className="req-send-review"><h3>Revisar envío</h3><p>Se enviarán los productos de este requerimiento para iniciar el proceso de Compras.</p><p><strong>Comentario:</strong> {comment.trim() || 'Sin comentario'}</p></section> : <>
          {detail.estado_actual === 'BORRADOR' && <div className="req-send"><ErpField label="Comentario de envío" hint="Opcional."><textarea maxLength={2000} value={comment} onChange={e => setComment(e.target.value)} /></ErpField><button ref={review} type="button" className="erp-button erp-button-primary" onClick={() => { setError(''); setConfirming(true); }}>Revisar envío</button></div>}
          <ErpDataTable rows={detail.tracker ?? []} rowKey={item => item.id} caption="Historial de eventos" columns={[
            { key: 'evento', label: 'Evento', render: item => item.tipo_evento }, { key: 'estado', label: 'Estado', render: item => <>{item.estado_anterior || '—'} → {item.estado_nuevo || '—'}</> },
            { key: 'usuario', label: 'Usuario', render: item => item.usuario_nombre || '—' }, { key: 'fecha', label: 'Fecha', render: item => new Date(item.creado_en).toLocaleString('es-PE') }, { key: 'comentario', label: 'Comentario', render: item => item.comentario || '—' },
          ]} />
        </>}
      </>}
      {error && <div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="No se pudo completar la operación" description={error} onRetry={!detail ? () => { setError(''); setLoading(true); setRetry(value => value + 1); } : undefined} /></div>}
      {notice && <p role="status" className="req-success">{notice}</p>}{sending && <p role="status">Enviando requerimiento…</p>}
    </div>
    <footer className="erp-dialog-actions">{confirming ? <><button ref={back} type="button" className="erp-button" disabled={sending} onClick={() => { if (lock.current) return; setConfirming(false); setError(''); requestAnimationFrame(() => review.current?.focus({ preventScroll: true })); }}>Volver</button><button type="button" className="erp-button erp-button-primary" disabled={sending} onClick={() => void send()}>{sending ? 'Enviando…' : 'Confirmar envío'}</button></> : <button type="button" className="erp-button" disabled={sending} onClick={() => { if (!lock.current) onClose(); }}>Cerrar detalle</button>}</footer>
  </dialog>;
}

export function Requerimientos() {
  const [showNew, setShowNew] = useState(false), [filters, setFilters] = useState(false);
  const [items, setItems] = useState<Requerimiento[]>([]), [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true), [error, setError] = useState<string | null>(null), [notice, setNotice] = useState('');
  const [searchInput, setSearchInput] = useState(''), [search, setSearch] = useState(''), [status, setStatus] = useState(''), [page, setPage] = useState(1);
  const [selected, setSelected] = useState<{ id: number; trigger: HTMLButtonElement } | null>(null);
  const sequence = useRef(0), scroll = useRef(0), newButton = useRef<HTMLButtonElement>(null), errorRef = useRef<HTMLDivElement>(null);
  const filterId = useId();
  const load = useCallback(async () => {
    const request = ++sequence.current; setLoading(true); setError(null);
    try { const data = await obtenerRequerimientos({ estado: status || undefined, buscar: search || undefined, limite: 25, offset: (page - 1) * 25 }); if (request === sequence.current) { setItems(data.items); setTotal(data.total); } }
    catch (failure) { if (request === sequence.current) setError(mensajeApi(failure, 'No se pudieron cargar los requerimientos. Reintenta conservando tus filtros.')); }
    finally { if (request === sequence.current) setLoading(false); }
  }, [status, search, page]);
  const invalidateRequests = useCallback(() => { sequence.current++; }, []);
  useEffect(() => { void load(); return invalidateRequests; }, [load, invalidateRequests]);
  useEffect(() => { if (searchInput.trim() === search) return; const timer = setTimeout(() => { setSearch(searchInput.trim()); setPage(1); }, 250); return () => clearTimeout(timer); }, [searchInput, search]);
  useEffect(() => { if (error && !showNew && !selected) errorRef.current?.focus(); }, [error, showNew, selected]);
  function returnToList() { setShowNew(false); requestAnimationFrame(() => { newButton.current?.focus({ preventScroll: true }); window.scrollTo(0, scroll.current); }); }
  return <div className="erp-page req-page">
    <div hidden={showNew} className="req-list">
      <ErpPageHeader title="Requerimientos" level={2} description="Solicitudes internas de compra y su seguimiento." actions={<button ref={newButton} type="button" className="erp-button erp-button-primary" onClick={() => { scroll.current = window.scrollY; setShowNew(true); setNotice(''); requestAnimationFrame(() => document.querySelector<HTMLElement>('.nuevo-requerimiento-card h2')?.focus()); }}>Nuevo requerimiento</button>} />
      {notice && <p role="status" className="req-success">{notice}</p>}
      <section className="erp-card req-list-card">
        <div className="req-filter-bar"><ErpField label="Buscar requerimiento"><input type="search" value={searchInput} maxLength={100} placeholder="Código, proyecto o solicitud" onChange={e => setSearchInput(e.target.value)} /></ErpField>
          <button type="button" className="erp-button" aria-expanded={filters} aria-controls={filterId} onClick={() => setFilters(value => !value)}><IconFiltrar size={17} aria-hidden="true" />Filtros</button>
          <button type="button" className="erp-button" onClick={() => { setSearchInput(''); setSearch(''); setStatus(''); setPage(1); }}>Limpiar filtros</button><button type="button" className="erp-button" disabled={loading} onClick={() => void load()}>Actualizar</button>
        </div>
        <div id={filterId} className="req-status-filter" hidden={!filters}><ErpField label="Estado"><select value={status} onChange={e => { setStatus(e.target.value); setPage(1); }}><option value="">Todos los estados</option><option value="BORRADOR">Borrador</option><option value="ENVIADO">Enviado</option></select></ErpField></div>
        {error && <div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="No se pudo cargar el listado" description={error} onRetry={() => void load()} /></div>}
        {loading ? <ErpState kind="loading" title="Cargando requerimientos…" /> : !error && !items.length ? <ErpState kind="empty" title="Sin requerimientos" description={search || status ? 'No hay resultados para estos filtros. Prueba otra búsqueda.' : 'Las solicitudes disponibles aparecerán aquí.'} /> : !error && <div className="erp-table-scroll" role="region" aria-label="Requerimientos de compra" tabIndex={0}>
          <table className="erp-table req-table"><caption>{total} solicitudes en el alcance actual</caption><thead><tr><th scope="col">Requerimiento</th><th scope="col">Área / Almacén</th><th scope="col">Proyecto</th><th scope="col">Estado</th><th scope="col">Acción</th></tr></thead><tbody>{items.map(item => <tr key={item.id}><td><strong>{item.codigo}</strong><span>{item.fecha}</span></td><td><strong>{item.area_nombre}</strong><span>{item.almacen_nombre}</span></td><td>{item.proyecto_nombre || 'Sin proyecto'}</td><td><ErpStatusBadge tone={item.estado_actual === 'ENVIADO' ? 'success' : 'neutral'}>{item.estado_actual}</ErpStatusBadge></td><td><button type="button" className="erp-button" aria-label={`Ver requerimiento ${item.codigo}`} onClick={e => setSelected({ id: item.id, trigger: e.currentTarget })}>Ver detalle</button></td></tr>)}</tbody></table>
        </div>}
        <ErpPagination page={page} pages={Math.max(1, Math.ceil(total / 25))} total={total} disabled={loading} onChange={setPage} />
      </section>
    </div>
    {showNew && <NuevoRequerimiento onVolver={returnToList} onGuardado={result => { setNotice(`${result.codigo} guardado. Estado: ${result.estado_actual}.`); returnToList(); void load(); }} />}
    {selected && <DetalleRequerimiento id={selected.id} trigger={selected.trigger} onClose={() => setSelected(null)} onChanged={load} />}
  </div>;
}
