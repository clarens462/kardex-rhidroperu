import { useEffect, useId, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate, useOutletContext } from 'react-router-dom';
import { Eye, LogOut, X } from 'lucide-react';
import { useAuth } from '../auth/AuthContext';
import { mensajeApi } from '../api/client';
import { obtenerMiOrden, obtenerMisOrdenes, obtenerPdfMiOrden, responderMiOrden } from '../api/portalProveedor';
import type { AccionProveedor, OrdenProveedor, OrdenProveedorResumen } from '../api/portalProveedor';
import { ErpDataTable } from '../components/erp/ErpDataTable';
import { ErpField, ErpFormSection } from '../components/erp/ErpForm';
import { ErpPageHeader, ErpState, ErpStatusBadge } from '../components/erp/ErpFeedback';
import { ErpPrivateFilePreview } from '../components/erp/ErpPrivateFilePreview';
import type { DocumentoPrivado } from '../components/erp/ErpPrivateFilePreview';
import './PortalProveedor.css';
import { PlatformBrand } from '../components/PlatformBrand';

const estados: Record<string, string> = { ENVIADA_PROVEEDOR: 'Enviada al proveedor', VISTA_PROVEEDOR: 'Vista por el proveedor', ACEPTADA_PROVEEDOR: 'Aceptada', OBSERVADA_PROVEEDOR: 'Observada', RECHAZADA_PROVEEDOR: 'Rechazada', CANCELADA: 'Cancelada', CERRADA: 'Cerrada' };
const acciones: Record<AccionProveedor, string> = { ACEPTAR: 'Aceptar orden', OBSERVAR: 'Observar orden', RECHAZAR: 'Rechazar orden' };
const pendiente = (estado: string) => ['ENVIADA_PROVEEDOR', 'VISTA_PROVEEDOR'].includes(estado);
const dinero = (valor: string | number, moneda: string) => new Intl.NumberFormat('es-PE', { style: 'currency', currency: moneda }).format(Number(valor));
function Estado({ value }: { value: string }) { return <ErpStatusBadge tone={value === 'ACEPTADA_PROVEEDOR' ? 'success' : value === 'RECHAZADA_PROVEEDOR' ? 'danger' : pendiente(value) || value === 'OBSERVADA_PROVEEDOR' ? 'warning' : 'neutral'}>{estados[value] || value}</ErpStatusBadge>; }
interface ContextoPortal { items: OrdenProveedorResumen[]; total: number; loading: boolean; error: string; recargar: () => void }
const usePortal = () => useOutletContext<ContextoPortal>();

export function PortalProveedor() {
  const { usuario, cerrarSesion } = useAuth(), navigate = useNavigate(), location = useLocation();
  const [items, setItems] = useState<OrdenProveedorResumen[]>([]), [total, setTotal] = useState(0), [loading, setLoading] = useState(true), [error, setError] = useState(''), [version, setVersion] = useState(0);
  const main = useRef<HTMLElement>(null);
  function recargar() { setLoading(true); setVersion(value => value + 1); }
  useEffect(() => {
    const controller = new AbortController();
    obtenerMisOrdenes(controller.signal).then(data => { setItems(data.items); setTotal(data.total); setError(''); }).catch(e => { if (!controller.signal.aborted) setError(mensajeApi(e)); }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [version]);
  useEffect(() => { main.current?.focus({ preventScroll: true }); document.title = 'Portal de proveedores · Kardex'; }, [location.pathname]);
  return <div className="supplier-portal">
    <a className="supplier-skip" href="#supplier-content">Ir al contenido</a>
    <header className="supplier-header"><Link to="/proveedor" className="supplier-brand"><div><PlatformBrand /><small>Portal de proveedores</small></div></Link><div className="supplier-session"><span>{usuario?.nombre}<small>{usuario?.username}</small></span><button className="erp-button" type="button" onClick={() => { cerrarSesion(); navigate('/login', { replace: true }); }}><LogOut size={17} aria-hidden="true" />Cerrar sesión</button></div></header>
    <nav className="supplier-nav" aria-label="Portal del proveedor"><NavLink to="/proveedor" end>Inicio</NavLink><NavLink to="solicitudes">Solicitudes para cotizar</NavLink><NavLink to="cotizaciones">Mis cotizaciones</NavLink><NavLink to="ordenes">Órdenes de compra</NavLink><NavLink to="empresa">Mi empresa</NavLink></nav>
    <main id="supplier-content" ref={main} tabIndex={-1}><Outlet context={{ items, total, loading, error, recargar } satisfies ContextoPortal} /></main>
    <footer className="supplier-footer">Acceso exclusivo a las operaciones de tu proveedor autorizado.</footer>
  </div>;
}

export function PortalInicio() {
  const { usuario } = useAuth(), { items, total, loading, error, recargar } = usePortal();
  return <div className="supplier-page"><ErpPageHeader title={`Bienvenido, ${usuario?.nombre || 'proveedor'}`} description="Consulta tus órdenes de compra y comunica tu respuesta al equipo de Compras." />
    {loading ? <ErpState kind="loading" title="Consultando tus operaciones…" /> : error ? <ErpState kind="error" title="No se pudieron consultar las órdenes" description={error} onRetry={recargar} /> : <ErpFormSection title="Operaciones disponibles"><dl className="supplier-summary"><div><dt>Órdenes de compra recibidas</dt><dd>{total}</dd></div><div><dt>Pendientes de respuesta</dt><dd>{items.filter(item => pendiente(item.estado)).length}</dd></div></dl>{!total && <p>Aún no tienes órdenes de compra enviadas a tu proveedor.</p>}<Link className="erp-button erp-button-primary" to="ordenes">Consultar órdenes de compra</Link></ErpFormSection>}
    <ErpFormSection title="Tu espacio de trabajo"><p>En Órdenes de compra puedes consultar el detalle, ver y descargar el PDF y aceptar, observar o rechazar una orden pendiente.</p><p>Solicitudes para cotizar y Mis cotizaciones están pendientes de habilitación. Mi empresa muestra únicamente los datos verificados de tu sesión.</p></ErpFormSection>
  </div>;
}

export function PortalPendiente({ tipo }: { tipo: 'solicitudes' | 'cotizaciones' }) {
  return <div className="supplier-page"><ErpPageHeader title={tipo === 'solicitudes' ? 'Solicitudes para cotizar' : 'Mis cotizaciones'} description="Funcionalidad pendiente de habilitación." /><ErpState kind="empty" title="Próximamente disponible" description={tipo === 'solicitudes' ? 'La recepción de invitaciones para cotizar aún no está habilitada. Aquí no se muestran solicitudes.' : 'El registro y la consulta de cotizaciones del proveedor aún no están habilitados.'} /><Link className="erp-button" to="/proveedor">Volver al inicio</Link></div>;
}

export function PortalEmpresa() {
  const { usuario } = useAuth();
  return <div className="supplier-page"><ErpPageHeader title="Mi empresa" description="Información verificada de tu sesión. Solo lectura." /><ErpFormSection title="Vinculación autorizada"><dl className="supplier-data"><div><dt>Identificador de proveedor</dt><dd>{usuario?.proveedor_id ?? 'No disponible'}</dd></div><div><dt>Identificador de tenant</dt><dd>{usuario?.tenant_id ?? 'No disponible'}</dd></div><div><dt>Usuario</dt><dd>{usuario?.username}</dd></div><div><dt>Nombre del usuario</dt><dd>{usuario?.nombre}</dd></div></dl><p>La sesión no incluye la razón social, el RUC ni la dirección actual de la empresa y no existe un contrato de consulta de su ficha en este portal. Estos datos quedan pendientes; no se deducen de documentos históricos.</p></ErpFormSection></div>;
}

function DetalleOrden({ id, trigger, cerrar, actualizar }: { id: number; trigger: HTMLButtonElement; cerrar: () => void; actualizar: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null), close = useRef<HTMLButtonElement>(null), back = useRef<HTMLButtonElement>(null), review = useRef<HTMLButtonElement>(null), errorRef = useRef<HTMLDivElement>(null), lock = useRef(false), title = useId();
  const [item, setItem] = useState<OrdenProveedor | null>(null), [loading, setLoading] = useState(true), [error, setError] = useState(''), [aviso, setAviso] = useState(''), [busy, setBusy] = useState(false), [version, setVersion] = useState(0);
  const [accion, setAccion] = useState<AccionProveedor>('ACEPTAR'), [comentario, setComentario] = useState(''), [revision, setRevision] = useState(false);
  const [pdf, setPdf] = useState<DocumentoPrivado | null>(null);
  useEffect(() => {
    const modal = dialog.current, scroll = window.scrollY;
    modal?.showModal(); close.current?.focus({ preventScroll: true });
    return () => { modal?.close(); const target = trigger.isConnected ? trigger : document.querySelector<HTMLElement>('.supplier-page input[type=search], #supplier-content'); target?.focus({ preventScroll: true }); window.scrollTo(0, scroll); };
  }, [trigger]);
  useEffect(() => {
    const controller = new AbortController();
    obtenerMiOrden(id, controller.signal).then(setItem).catch(e => { if (!controller.signal.aborted) setError(mensajeApi(e)); }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [id, version]);
  useEffect(() => { if (error) errorRef.current?.focus(); }, [error]);
  useEffect(() => { if (revision) back.current?.focus(); }, [revision]);
  async function confirmar() {
    if (lock.current || !revision || !item || !pendiente(item.estado) || item.respuesta_proveedor) return;
    lock.current = true; setBusy(true); setError('');
    try {
      const result = await responderMiOrden(id, accion, comentario);
      setItem(actual => actual ? { ...actual, estado: result.estado_nuevo } : actual); setRevision(false); setAviso(`Respuesta registrada: ${estados[result.estado_nuevo] || result.estado_nuevo}.`); actualizar();
      // Reload the authoritative response history, without ever repeating the POST.
      try { setItem(await obtenerMiOrden(id)); } catch { setAviso('Respuesta registrada. Cierra y vuelve a abrir el detalle para consultar el seguimiento actualizado.'); }
      requestAnimationFrame(() => close.current?.focus({ preventScroll: true }));
    } catch (e) { setError(mensajeApi(e)); } finally { lock.current = false; setBusy(false); }
  }
  return <dialog ref={dialog} className="erp-dialog supplier-dialog" aria-labelledby={title} aria-busy={busy} onCancel={e => { e.preventDefault(); if (!lock.current) cerrar(); }}>
    <ErpPrivateFilePreview documento={pdf} onClose={() => setPdf(null)} />
    <header className="erp-dialog-header"><h2 id={title}>{revision ? 'Confirmar respuesta' : item?.codigo || 'Detalle de la orden'}</h2><button ref={close} className="erp-button" type="button" aria-label="Cerrar detalle" disabled={busy} onClick={() => { if (!lock.current) cerrar(); }}><X size={18} aria-hidden="true" /></button></header>
    <div className="erp-dialog-body">{loading ? <ErpState kind="loading" title="Cargando orden…" /> : item && <>
      <dl className="supplier-data"><div><dt>Empresa compradora</dt><dd>{item.empresa_compradora ? `${item.empresa_compradora.razon_social} · RUC ${item.empresa_compradora.ruc}` : 'Orden histórica sin instantánea fiscal'}</dd></div><div><dt>Orden / versión</dt><dd>{item.codigo} · v{item.version}</dd></div><div><dt>Estado</dt><dd><Estado value={item.estado} /></dd></div><div><dt>Proveedor de la orden</dt><dd>{item.proveedor}{item.proveedor_ruc && ` · RUC ${item.proveedor_ruc}`}</dd></div><div><dt>Fecha / moneda</dt><dd>{item.fecha_emision} · {item.moneda}</dd></div><div><dt>Proyecto</dt><dd>{item.proyecto || 'Sin proyecto'}</dd></div><div><dt>Cotización de referencia</dt><dd>{item.cotizacion_numero || 'Sin referencia'}</dd></div></dl>
      <ErpDataTable rows={item.detalles} rowKey={linea => linea.id} caption="Productos de la orden" columns={[
        { key: 'producto', label: 'Producto', render: linea => linea.descripcion }, { key: 'unidad', label: 'Unidad', render: linea => linea.unidad }, { key: 'cantidad', label: 'Cantidad', render: linea => String(linea.cantidad_ordenada) }, { key: 'precio', label: `Precio unitario ${item.moneda}`, render: linea => String(linea.precio_unitario) }, { key: 'subtotal', label: 'Subtotal', render: linea => dinero(linea.subtotal, item.moneda) },
      ]} />
      <dl className="supplier-amounts"><div><dt>Subtotal registrado</dt><dd>{dinero(item.subtotal, item.moneda)}</dd></div><div><dt>IGV registrado ({Number(item.igv_porcentaje)} %)</dt><dd>{dinero(item.igv_monto, item.moneda)}</dd></div><div><dt>Total de la orden</dt><dd><strong>{dinero(item.total, item.moneda)}</strong></dd></div></dl>
      <section aria-label="Condiciones de la orden"><h3>Condiciones</h3><dl className="supplier-data">{[['Condiciones generales', item.condiciones_generales], ['Pago', item.condiciones_pago], ['Plazo de entrega', item.plazo_entrega], ['Garantía', item.garantia], ['Lugar de entrega', item.lugar_entrega], ['Observación', item.observacion]].map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value || 'No especificado'}</dd></div>)}</dl></section>
      {revision ? <section className="supplier-review"><h3>{acciones[accion]}</h3><p>Se registrará esta respuesta para {item.codigo}, versión {item.version}. Esta versión admite una sola respuesta.</p><p>Comentario: {comentario.trim() || 'Sin comentario'}</p><p>No se ejecutará ningún pago ni movimiento de inventario.</p></section> : <>
        <button type="button" className="erp-button" disabled={busy} onClick={() => setPdf({ nombre: `${item.codigo}.pdf`, cargar: () => obtenerPdfMiOrden(id) })}>Ver PDF de la orden</button>
        {item.respuesta_proveedor && <section><h3>Respuesta registrada</h3><p>{item.respuesta_proveedor.tipo} · {new Date(item.respuesta_proveedor.creado_en).toLocaleString('es-PE')}</p><p>{item.respuesta_proveedor.comentario || 'Sin comentario'}</p>{item.respuesta_proveedor.propuesta && <p>Propuesta registrada: {JSON.stringify(item.respuesta_proveedor.propuesta)}</p>}</section>}
        {pendiente(item.estado) && !item.respuesta_proveedor && <form onSubmit={e => { e.preventDefault(); if (lock.current) return; if (accion !== 'ACEPTAR' && !comentario.trim()) { setError('Indica un comentario para observar o rechazar la orden.'); return; } setError(''); setRevision(true); }}><fieldset disabled={busy}><legend>Responder esta orden</legend><ErpField label="Respuesta" required><select value={accion} onChange={e => setAccion(e.target.value as AccionProveedor)}>{Object.entries(acciones).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></ErpField><ErpField label="Comentario" required={accion !== 'ACEPTAR'} hint={accion === 'ACEPTAR' ? 'Opcional al aceptar.' : 'Obligatorio al observar o rechazar.'}><textarea maxLength={5000} rows={3} value={comentario} onChange={e => setComentario(e.target.value)} /></ErpField></fieldset><button ref={review} className="erp-button erp-button-primary" type="submit" disabled={busy}>Revisar respuesta</button></form>}
      </>}
    </>}{error && <div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="No se pudo completar la operación" description={error} onRetry={!item ? () => { setError(''); setLoading(true); setVersion(value => value + 1); } : undefined} /></div>}{aviso && <p className="supplier-success" role="status">{aviso}</p>}{busy && <p role="status">Procesando…</p>}</div>
    <footer className="erp-dialog-actions">{revision ? <><button ref={back} className="erp-button" type="button" disabled={busy} onClick={() => { if (!lock.current) { setRevision(false); setError(''); requestAnimationFrame(() => review.current?.focus({ preventScroll: true })); } }}>Volver a editar</button><button className="erp-button erp-button-primary" type="button" disabled={busy} onClick={() => void confirmar()}>Confirmar respuesta</button></> : <button className="erp-button" type="button" disabled={busy} onClick={() => { if (!lock.current) cerrar(); }}>Cerrar detalle</button>}</footer>
  </dialog>;
}

export function PortalOrdenes() {
  const { items, loading, error, recargar } = usePortal(), [selected, setSelected] = useState<{ id: number; trigger: HTMLButtonElement } | null>(null);
  return <div className="supplier-page"><ErpPageHeader title="Órdenes de compra" description="Órdenes enviadas a tu proveedor. Consulta el detalle antes de responder." actions={<button className="erp-button" type="button" disabled={loading} onClick={recargar}>Actualizar</button>} />
    {loading ? <ErpState kind="loading" title="Cargando tus órdenes…" /> : error ? <ErpState kind="error" title="No se pudieron cargar las órdenes" description={error} onRetry={recargar} /> : !items.length ? <ErpState kind="empty" title="Aún no tienes órdenes de compra" description="Las órdenes aparecerán cuando el equipo de Compras las envíe a tu proveedor." /> : <ErpDataTable rows={items} rowKey={item => item.id} caption="Mis órdenes de compra" searchText={item => `${item.codigo} ${item.proyecto || ''} ${item.estado}`} searchLabel="Buscar orden o proyecto" columns={[
      { key: 'orden', label: 'Orden / fecha', render: item => <><strong>{item.codigo} · v{item.version}</strong><span>{item.fecha_emision}</span></>, value: item => item.codigo }, { key: 'proyecto', label: 'Proyecto', render: item => item.proyecto || 'Sin proyecto' }, { key: 'estado', label: 'Estado', render: item => <Estado value={item.estado} /> }, { key: 'total', label: 'Total / moneda', render: item => <span className="supplier-money">{dinero(item.total, item.moneda)}</span> }, { key: 'accion', label: 'Acción', render: item => <button className="erp-button" type="button" onClick={e => setSelected({ id: item.id, trigger: e.currentTarget })}><Eye size={17} aria-hidden="true" />Ver detalle</button> },
    ]} />}
    {selected && <DetalleOrden id={selected.id} trigger={selected.trigger} cerrar={() => setSelected(null)} actualizar={recargar} />}
  </div>;
}
