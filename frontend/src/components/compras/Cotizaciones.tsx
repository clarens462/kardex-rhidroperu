import { useEffect, useId, useRef, useState } from 'react';
import { Eye } from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import { useAuth } from '../../auth/AuthContext';
import { mensajeApi } from '../../api/client';
import { obtenerRequerimientos } from '../../api/requerimientos';
import { aprobarCotizacionPago, enviarCotizacionesRevision, obtenerCotizacion, obtenerCotizacionesRequerimiento } from '../../api/cotizaciones';
import { obtenerArchivoCotizacion, subirArchivoCotizacion } from '../../api/cotizacionArchivos';
import type { CotizacionDocumento } from '../../api/cotizacionArchivos';
import type { Cotizacion } from '../../types/cotizacion';
import type { RequerimientoResumen } from '../../types/requerimiento';
import { ErpDataTable, ErpPagination } from '../erp/ErpDataTable';
import { ErpField, ErpFormSection } from '../erp/ErpForm';
import { ErpPageHeader, ErpState, ErpStatusBadge } from '../erp/ErpFeedback';
import { ErpPrivateFilePreview } from '../erp/ErpPrivateFilePreview';
import type { DocumentoPrivado } from '../erp/ErpPrivateFilePreview';
import { IconCerrar } from '../../ui/iconBank';
import { useErpConfirmation } from '../erp/useErpConfirmation';
import { NuevaCotizacion } from './NuevaCotizacion';
import './Cotizaciones.css';

interface Props { onSeleccionarCotizacion?: (item: Cotizacion) => void; onCotizacionesCargadas?: (items: Cotizacion[]) => void }
const estados: Record<string, string> = { REGISTRADA: 'Registrada', PENDIENTE_REVISION: 'Pendiente de revisión', APROBADA_PAGO: 'Aprobada para pago', RECHAZADA: 'Rechazada', PAGADA: 'Pagada', OBSERVADA: 'Observada' };
function dinero(value: string | number, moneda: string) { try { return new Intl.NumberFormat('es-PE', { style: 'currency', currency: moneda }).format(Number(value)); } catch { return `${moneda} ${value}`; } }

function DetalleCotizacion({ id, trigger, gestion, aprueba, onCerrar, onCambio, onSeleccionar }: {
  id: number; trigger: HTMLButtonElement | null; gestion: boolean; aprueba: boolean; onCerrar: () => void; onCambio: () => void; onSeleccionar?: (item: Cotizacion) => void;
}) {
  const modal = useRef<HTMLDialogElement>(null), close = useRef<HTMLButtonElement>(null), back = useRef<HTMLButtonElement>(null), approval = useRef<HTMLButtonElement>(null), fileInput = useRef<HTMLInputElement>(null), errorRef = useRef<HTMLDivElement>(null);
  const titleId = useId(), lock = useRef(false);
  const [item, setItem] = useState<CotizacionDocumento | null>(null), [loading, setLoading] = useState(true), [version, setVersion] = useState(0);
  const [archivo, setArchivo] = useState<File | null>(null), [observacion, setObservacion] = useState('');
  const [ocupado, setOcupado] = useState(false), [confirmando, setConfirmando] = useState(false), [error, setError] = useState(''), [aviso, setAviso] = useState('');
  const [documento, setDocumento] = useState<DocumentoPrivado | null>(null);
  useEffect(() => {
    const element = modal.current, position = { x: window.scrollX, y: window.scrollY };
    element?.showModal(); close.current?.focus({ preventScroll: true });
    return () => { element?.close(); const target = trigger?.isConnected ? trigger : document.querySelector<HTMLInputElement>('.cot-main input[type=search]'); target?.focus({ preventScroll: true }); window.scrollTo(position.x, position.y); };
  }, [trigger]);
  useEffect(() => {
    let active = true;
    obtenerCotizacion(id).then(data => { if (active) setItem(data as CotizacionDocumento); }).catch(e => { if (active) setError(mensajeApi(e)); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [id, version]);
  useEffect(() => { if (error) errorRef.current?.focus(); }, [error]);
  useEffect(() => { if (confirmando) back.current?.focus({ preventScroll: true }); }, [confirmando]);
  const puedeSubir = gestion && item && ['REGISTRADA', 'OBSERVADA'].includes(item.estado);
  async function ejecutar(action: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true; setOcupado(true); setError(''); setAviso('');
    try { await action(); } catch (e) { setError(mensajeApi(e)); } finally { lock.current = false; setOcupado(false); }
  }
  async function cargar() {
    if (!item || !puedeSubir || !archivo || lock.current) return;
    if (!archivo.size || archivo.size > 20 * 1024 * 1024 || !/\.(pdf|jpe?g|png)$/i.test(archivo.name)) { setError('Selecciona un PDF, JPG, JPEG o PNG no vacío de hasta 20 MB.'); return; }
    await ejecutar(async () => {
      const result = await subirArchivoCotizacion(id, archivo, observacion);
      setItem(actual => actual ? { ...actual, archivo_actual: result } : actual); setArchivo(null); setObservacion(''); if (fileInput.current) fileInput.current.value = '';
      setAviso(`Documento privado guardado. Versión ${result.version}.`); onCambio();
    });
  }
  async function aprobar() {
    if (!item || !aprueba || item.estado !== 'PENDIENTE_REVISION' || !confirmando) return;
    await ejecutar(async () => {
      const result = await aprobarCotizacionPago(id);
      setItem(actual => actual ? { ...actual, estado: result.estado_cotizacion } : actual); setConfirmando(false);
      setAviso(`Estado: ${result.estado_cotizacion}. Propuestas descartadas: ${result.cotizaciones_descartadas}. No se ejecutó ningún pago.`); onCambio();
    });
  }
  return <dialog ref={modal} className="erp-dialog cot-dialog" aria-labelledby={titleId} aria-busy={ocupado} onCancel={e => { e.preventDefault(); if (!lock.current) onCerrar(); }}>
    <ErpPrivateFilePreview documento={documento} onClose={() => setDocumento(null)} />
    <header className="erp-dialog-header"><h2 id={titleId}>{confirmando ? 'Aprobar cotización para pago' : item?.numero || `Detalle de cotización #${id}`}</h2><button ref={close} type="button" className="erp-button" aria-label="Cerrar detalle de cotización" disabled={ocupado} onClick={() => { if (!lock.current) onCerrar(); }}><IconCerrar size={18} aria-hidden="true" /></button></header>
    <div className="erp-dialog-body">
      {loading ? <ErpState kind="loading" title="Cargando cotización…" /> : item && <>
        <dl className="cot-context"><div><dt>Proveedor / número</dt><dd>{item.proveedor} · {item.numero || `#${item.id}`}</dd></div><div><dt>Fecha / moneda</dt><dd>{item.fecha} · {item.moneda}</dd></div><div><dt>Prioridad</dt><dd>{item.prioridad}</dd></div><div><dt>Estado</dt><dd><ErpStatusBadge tone={item.estado === 'APROBADA_PAGO' ? 'success' : 'neutral'}>{estados[item.estado] || item.estado}</ErpStatusBadge></dd></div><div><dt>Requerimiento</dt><dd>{item.requerimiento_codigo}</dd></div></dl>
        <ErpDataTable rows={item.detalles || []} rowKey={linea => linea.id} caption="Productos y precios de la cotización" columns={[
          { key: 'producto', label: 'Producto', render: linea => linea.descripcion }, { key: 'unidad', label: 'Unidad', render: linea => linea.unidad }, { key: 'cantidad', label: 'Cantidad', render: linea => String(linea.cantidad_cotizada) },
          { key: 'precio', label: `Precio unitario ${item.moneda}`, render: linea => String(linea.precio_unitario) }, { key: 'subtotal', label: 'Subtotal', render: linea => dinero(linea.subtotal, item.moneda) },
        ]} />
        <p className="cot-detail-total">Importe total <strong>{dinero(item.importe_total, item.moneda)}</strong></p>
        {item.motivo_prioridad && <p>Motivo de prioridad: {item.motivo_prioridad}</p>}{item.observacion && <p>Observación: {item.observacion}</p>}
        {confirmando ? <section className="cot-approval-review"><h3>Confirmar selección de propuesta</h3><p>Se seleccionará esta propuesta de {item.proveedor}. Las otras propuestas en revisión se descartarán según el flujo existente.</p><p><strong>No se ejecutará ningún pago.</strong></p></section> : <>
          <section aria-label="Documento privado"><h3>Documento del proveedor</h3>{item.archivo_actual ? <div className="cot-document-current"><div><strong>{item.archivo_actual.nombre_original}</strong><span>{Math.ceil(item.archivo_actual.tamano_bytes / 1024)} KB · Versión {item.archivo_actual.version}</span></div><button type="button" className="erp-button" disabled={ocupado} onClick={() => setDocumento({ nombre: item.archivo_actual!.nombre_original, cargar: () => obtenerArchivoCotizacion(id) })}>Ver archivo</button></div> : <ErpState kind="empty" title="Archivo pendiente" description="Adjunta la propuesta antes de enviar las cotizaciones a revisión." />}
            {puedeSubir && <form className="cot-file-form" onSubmit={e => { e.preventDefault(); void cargar(); }}><fieldset disabled={ocupado}><legend>{item.archivo_actual ? 'Nueva versión' : 'Adjuntar documento'}</legend><ErpField label="Archivo de la cotización" required hint="PDF, JPG, JPEG o PNG. Máximo 20 MB. El servidor valida el contenido."><input ref={fileInput} type="file" accept=".pdf,.jpg,.jpeg,.png" onChange={e => setArchivo(e.target.files?.[0] || null)} /></ErpField><ErpField label="Observación del archivo"><input maxLength={2000} value={observacion} onChange={e => setObservacion(e.target.value)} /></ErpField></fieldset><button type="submit" className="erp-button erp-button-primary" disabled={ocupado || !archivo}>{ocupado ? 'Procesando…' : item.archivo_actual ? 'Cargar nueva versión' : 'Cargar archivo'}</button></form>}
          </section>
          <div className="cot-detail-actions">{aprueba && item.estado === 'PENDIENTE_REVISION' && <button ref={approval} type="button" className="erp-button erp-button-primary" disabled={ocupado} onClick={() => { setError(''); setConfirmando(true); }}>Aprobar para pago</button>}{gestion && item.estado === 'APROBADA_PAGO' && onSeleccionar && <button type="button" className="erp-button erp-button-primary" disabled={ocupado} onClick={() => { if (!lock.current) { onSeleccionar(item); onCerrar(); } }}>Usar para OC</button>}</div>
        </>}
      </>}
      {error && <div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="No se pudo completar la operación" description={error} onRetry={!item ? () => { setError(''); setLoading(true); setVersion(value => value + 1); } : undefined} /></div>}{aviso && <p role="status" className="cotizaciones-feedback-success">{aviso}</p>}{ocupado && <p role="status">Procesando…</p>}
    </div>
    <footer className="erp-dialog-actions">{confirmando ? <><button ref={back} type="button" className="erp-button" disabled={ocupado} onClick={() => { if (lock.current) return; setConfirmando(false); setError(''); requestAnimationFrame(() => approval.current?.focus({ preventScroll: true })); }}>Volver</button><button type="button" className="erp-button erp-button-primary" disabled={ocupado} onClick={() => void aprobar()}>Confirmar aprobación</button></> : <button type="button" className="erp-button" disabled={ocupado} onClick={() => { if (!lock.current) onCerrar(); }}>Cerrar detalle</button>}</footer>
  </dialog>;
}

export function Cotizaciones({ onCotizacionesCargadas, onSeleccionarCotizacion }: Props) {
  const { usuario } = useAuth(); const [params, setParams] = useSearchParams();
  const buscar = params.get('buscar_req') || '', pagina = Math.max(1, Math.floor(Number(params.get('pagina_req')) || 1)), reqParam = Number(params.get('req'));
  const [requerimientos, setRequerimientos] = useState<RequerimientoResumen[]>([]), [total, setTotal] = useState(0), [cotizaciones, setCotizaciones] = useState<CotizacionDocumento[]>([]);
  const [cargandoReq, setCargandoReq] = useState(true), [cargandoCot, setCargandoCot] = useState(true), [errorReq, setErrorReq] = useState(''), [errorCot, setErrorCot] = useState('');
  const [error, setError] = useState(''), [aviso, setAviso] = useState(''), [version, setVersion] = useState(0), [ocupado, setOcupado] = useState(false);
  const [nueva, setNueva] = useState<RequerimientoResumen | null>(null), [selected, setSelected] = useState<{ id: number; trigger: HTMLButtonElement | null } | null>(null);
  const lock = useRef(false), errorRef = useRef<HTMLDivElement>(null), newButton = useRef<HTMLButtonElement>(null), scroll = useRef(0);
  const { request, dialog } = useErpConfirmation();
  const requerimiento = requerimientos.find(item => item.id === reqParam) || requerimientos[0], requerimientoId = requerimiento?.id;
  const gestion = ['ADMIN', 'ALMACEN', 'HSE'].includes(usuario?.rol || ''), aprueba = ['ADMIN', 'CONTABILIDAD'].includes(usuario?.rol || '');
  function recargar() { setCargandoReq(true); setCargandoCot(true); setVersion(value => value + 1); }
  useEffect(() => {
    let active = true;
    obtenerRequerimientos({ buscar: buscar || undefined, limite: 25, offset: (pagina - 1) * 25 }).then(result => {
      if (!active) return; setRequerimientos(result.items); setTotal(result.total); setErrorReq('');
      if (!result.items.length) { setCotizaciones([]); setCargandoCot(false); onCotizacionesCargadas?.([]); }
    }).catch(e => { if (active) { setRequerimientos([]); setCotizaciones([]); setErrorReq(mensajeApi(e)); setCargandoCot(false); onCotizacionesCargadas?.([]); } }).finally(() => { if (active) setCargandoReq(false); });
    return () => { active = false; };
  }, [buscar, pagina, version, onCotizacionesCargadas]);
  useEffect(() => {
    if (!requerimientoId) return;
    let active = true;
    obtenerCotizacionesRequerimiento(requerimientoId).then(result => { if (active) { setCotizaciones(result.items as CotizacionDocumento[]); setErrorCot(''); onCotizacionesCargadas?.(result.items); } })
      .catch(e => { if (active) { setCotizaciones([]); setErrorCot(mensajeApi(e)); onCotizacionesCargadas?.([]); } }).finally(() => { if (active) setCargandoCot(false); });
    return () => { active = false; };
  }, [requerimientoId, version, buscar, pagina, onCotizacionesCargadas]);
  useEffect(() => { if (error && !selected) errorRef.current?.focus(); }, [error, selected]);
  function query(values: Record<string, string>) { setParams(actual => { const next = new URLSearchParams(actual); for (const [key, value] of Object.entries(values)) { if (value) next.set(key, value); else next.delete(key); } return next; }); setCotizaciones([]); setSelected(null); setError(''); setAviso(''); }
  function volver() { setNueva(null); requestAnimationFrame(() => { newButton.current?.focus({ preventScroll: true }); window.scrollTo(0, scroll.current); }); }
  const registradas = cotizaciones.filter(item => item.estado === 'REGISTRADA'), faltantes = registradas.filter(item => !item.archivo_actual);
  const puedeEnviar = gestion && requerimiento?.estado_actual === 'EN_COTIZACION' && registradas.length > 0;
  async function enviarRevision() {
    if (lock.current || !requerimiento || !puedeEnviar || faltantes.length) return;
    lock.current = true; setOcupado(true); setError(''); setAviso('');
    try {
      if (!await request({ title: 'Enviar cotizaciones a revisión', confirmLabel: 'Enviar a revisión', body: <><p>{requerimiento.codigo}. Se enviarán {registradas.length} cotizaciones registradas con sus archivos privados.</p><ul>{registradas.map(item => <li key={item.id}>{item.proveedor} · {item.numero} · Archivo: {item.archivo_actual?.nombre_original}</li>)}</ul></> })) return;
      const result = await enviarCotizacionesRevision(requerimiento.id); setAviso(`Cotizaciones enviadas: ${result.cotizaciones_enviadas}. Estado del requerimiento: ${result.estado_requerimiento}.`); recargar();
    } catch (e) { setError(mensajeApi(e)); } finally { lock.current = false; setOcupado(false); }
  }
  return <section className="cotizaciones-card" aria-busy={ocupado}>
    {dialog}
    <div className="cot-main" hidden={nueva !== null}>
      <ErpPageHeader level={2} title="Cotizaciones" description="Propuestas, documentos privados y selección de proveedor." actions={<button type="button" className="erp-button" disabled={ocupado} onClick={recargar}>Actualizar</button>} />
      <ErpFormSection title="01 — Seleccionar requerimiento" description="Busca y selecciona la solicitud que deseas cotizar.">
        <form className="cot-req-search" onSubmit={e => { e.preventDefault(); const value = String(new FormData(e.currentTarget).get('buscar_req') || '').trim(); setCargandoReq(true); setCargandoCot(true); query({ buscar_req: value, pagina_req: '1', req: '' }); }}>
          <ErpField label="Buscar requerimiento"><input key={buscar} name="buscar_req" type="search" maxLength={100} defaultValue={buscar} disabled={ocupado} /></ErpField><button type="submit" className="erp-button" disabled={ocupado}>Buscar</button>
          <ErpField label="Requerimiento"><select value={requerimientoId ?? ''} disabled={ocupado || cargandoReq} onChange={e => { setCargandoCot(true); query({ req: e.target.value }); }}>{!requerimientos.length && <option value="">Sin requerimientos disponibles</option>}{requerimientos.map(item => <option key={item.id} value={item.id}>{item.codigo} · {item.estado_actual}</option>)}</select></ErpField>
        </form>
        {total > 25 && <ErpPagination page={pagina} pages={Math.ceil(total / 25)} total={total} disabled={ocupado || cargandoReq} onChange={value => { setCargandoReq(true); setCargandoCot(true); query({ pagina_req: String(value), req: '' }); }} />}
        {errorReq && <ErpState kind="error" title="No se pudieron cargar requerimientos" description={errorReq} onRetry={recargar} />}
        {requerimiento && <dl className="cot-context"><div><dt>Requerimiento / estado</dt><dd>{requerimiento.codigo} · {requerimiento.estado_actual}</dd></div><div><dt>Área / almacén</dt><dd>{requerimiento.area_nombre} / {requerimiento.almacen_nombre}</dd></div><div><dt>Proyecto</dt><dd>{requerimiento.proyecto_nombre || 'Sin proyecto'}</dd></div><div><dt>Fecha</dt><dd>{requerimiento.fecha}</dd></div></dl>}
      </ErpFormSection>
      {error && <div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="Revisa la operación" description={error} /></div>}{aviso && <p role="status" className="cotizaciones-feedback-success">{aviso}</p>}
      <ErpFormSection title="02 — Cotizaciones del requerimiento" description="Consulta cada propuesta y gestiona su documento desde Ver detalle.">
        {cargandoReq || cargandoCot ? <ErpState kind="loading" title="Cargando cotizaciones…" /> : errorCot ? <ErpState kind="error" title="No se pudieron cargar las cotizaciones" description={errorCot} onRetry={recargar} /> : <div className="cot-list"><ErpDataTable rows={cotizaciones} rowKey={item => item.id} caption="Cotizaciones del requerimiento" searchText={item => `${item.proveedor} ${item.numero || ''} ${item.estado}`} searchLabel="Buscar cotizaciones" columns={[
          { key: 'proveedor', label: 'Proveedor / cotización', render: item => <><strong>{item.proveedor}</strong><span>{item.numero || 'Sin número'} · {item.fecha}</span></>, value: item => item.proveedor },
          { key: 'prioridad', label: 'Prioridad', render: item => item.prioridad }, { key: 'estado', label: 'Estado', render: item => <ErpStatusBadge tone={item.estado === 'APROBADA_PAGO' ? 'success' : item.estado === 'PENDIENTE_REVISION' ? 'warning' : 'neutral'}>{estados[item.estado] || item.estado}</ErpStatusBadge> },
          { key: 'importe', label: 'Importe / moneda', render: item => <span className="cot-money">{dinero(item.importe_total, item.moneda)}</span> }, { key: 'archivo', label: 'Archivo', render: item => item.archivo_actual ? `Versión ${item.archivo_actual.version}` : 'Pendiente' },
          { key: 'accion', label: 'Acción', render: item => <button type="button" className="erp-button" disabled={ocupado} onClick={e => setSelected({ id: item.id, trigger: e.currentTarget })}><Eye size={17} aria-hidden="true" />Ver detalle</button> },
        ]} /></div>}
      </ErpFormSection>
      <ErpFormSection title="03 — Acciones del flujo" description={requerimiento ? `Acciones disponibles para ${requerimiento.codigo}.` : 'Selecciona un requerimiento.'}>
        <div className="cot-flow-actions">{gestion && requerimiento && ['ENVIADO', 'EN_COTIZACION'].includes(requerimiento.estado_actual) && <button ref={newButton} type="button" className="erp-button erp-button-primary" disabled={ocupado || cargandoReq || cargandoCot} onClick={() => { scroll.current = window.scrollY; setNueva(requerimiento); setAviso(''); requestAnimationFrame(() => document.querySelector<HTMLElement>('.nueva-cotizacion-card h2')?.focus()); }}>Nueva cotización</button>}{puedeEnviar && <button type="button" className="erp-button" disabled={ocupado || cargandoReq || cargandoCot || !!faltantes.length} onClick={() => void enviarRevision()}>Enviar a revisión</button>}</div>
        {puedeEnviar && !!faltantes.length && <div className="cot-missing" role="status"><p>Adjunta el archivo de estas cotizaciones antes de enviar a revisión:</p><ul>{faltantes.map(item => <li key={item.id}>{item.proveedor} · {item.numero || `Cotización #${item.id}`}: archivo pendiente.</li>)}</ul></div>}
        <p className="cot-help">La aprobación y el uso para OC se realizan dentro del detalle, según el estado y los permisos.</p>
      </ErpFormSection>
    </div>
    {nueva && <NuevaCotizacion key={nueva.id} requerimientoId={nueva.id} onCancelar={volver} onCreada={id => { if (id === undefined) volver(); else setNueva(null); setAviso(id !== undefined ? 'Cotización registrada. Adjunta el documento del proveedor en el detalle.' : 'Cotización registrada. Localízala por su número y proveedor para adjuntar el documento.'); recargar(); if (id !== undefined) setSelected({ id, trigger: newButton.current }); }} />}
    {selected && <DetalleCotizacion id={selected.id} trigger={selected.trigger} gestion={gestion} aprueba={aprueba} onCerrar={() => setSelected(null)} onCambio={recargar} onSeleccionar={onSeleccionarCotizacion} />}
  </section>;
}
