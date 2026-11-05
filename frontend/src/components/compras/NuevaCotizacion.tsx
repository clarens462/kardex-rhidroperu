import { useEffect, useMemo, useRef, useState } from 'react';
import { crearCotizacion, obtenerProveedoresCotizacion } from '../../api/cotizaciones';
import { obtenerRequerimiento } from '../../api/requerimientos';
import { mensajeApi } from '../../api/client';
import { esUnidadEntera, formatearCantidad } from '../../utils/cantidades';
import { ErpField, ErpFormSection } from '../erp/ErpForm';
import { ErpConfirmationDialog, ErpState } from '../erp/ErpFeedback';
import { useErpConfirmation } from '../erp/useErpConfirmation';
import './NuevaCotizacion.css';

interface Proveedor { id: number; razon_social: string }
interface Detalle { id: number; descripcion_snapshot: string; unidad_snapshot: string; cantidad: number | string; producto_codigo?: string }
interface Props { requerimientoId: number; onCreada?: (id?: number) => void; onCancelar?: () => void }
interface Revision { proveedor: number; numero: string; fecha: string; moneda: string; prioridad: string; motivo: string; observacion: string; lineas: { item: Detalle; cantidad: string; precio: string }[]; total: number }
const fechaLocal = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);

export function NuevaCotizacion({ requerimientoId, onCreada, onCancelar }: Props) {
  const [proveedores, setProveedores] = useState<Proveedor[]>([]), [detalles, setDetalles] = useState<Detalle[]>([]), [codigoReq, setCodigoReq] = useState('');
  const [proveedor, setProveedor] = useState(''), [numero, setNumero] = useState(''), [fecha, setFecha] = useState(fechaLocal), initialDate = useRef(fecha);
  const [moneda, setMoneda] = useState('PEN'), [prioridad, setPrioridad] = useState('NORMAL'), [motivo, setMotivo] = useState(''), [observacion, setObservacion] = useState('');
  const [cantidades, setCantidades] = useState<Record<number, string>>({}), [precios, setPrecios] = useState<Record<number, string>>({});
  const [cargando, setCargando] = useState(true), [version, setVersion] = useState(0), [procesando, setProcesando] = useState(false), [descartando, setDescartando] = useState(false);
  const [error, setError] = useState(''), [errorCarga, setErrorCarga] = useState(''), [revision, setRevision] = useState<Revision | null>(null);
  const lock = useRef(false), errorRef = useRef<HTMLDivElement>(null), form = useRef<HTMLFormElement>(null), review = useRef<HTMLButtonElement>(null);
  const { request, dialog } = useErpConfirmation();
  useEffect(() => {
    let active = true;
    Promise.all([obtenerProveedoresCotizacion(), obtenerRequerimiento(requerimientoId)]).then(([lista, requerimiento]) => {
      if (!active) return;
      const items: Detalle[] = requerimiento.detalles ?? [];
      setProveedores(lista as Proveedor[]); setDetalles(items); setCodigoReq(requerimiento.codigo);
      setCantidades(Object.fromEntries(items.map(item => [item.id, String(item.cantidad)])));
    }).catch(e => { if (active) setErrorCarga(mensajeApi(e, 'No se pudieron cargar proveedores y productos.')); }).finally(() => { if (active) setCargando(false); });
    return () => { active = false; };
  }, [requerimientoId, version]);
  useEffect(() => { if (error && !revision) errorRef.current?.focus(); }, [error, revision]);
  const total = useMemo(() => detalles.reduce((suma, item) => suma + (Number(cantidades[item.id]) || 0) * (Number(precios[item.id]) || 0), 0), [detalles, cantidades, precios]);
  const importe = (value: number, currency = moneda) => new Intl.NumberFormat('es-PE', { style: 'currency', currency }).format(value);
  async function volver() {
    if (lock.current || revision) return;
    const dirty = !!(proveedor || numero || motivo || observacion || moneda !== 'PEN' || prioridad !== 'NORMAL' || fecha !== initialDate.current || Object.keys(precios).length || detalles.some(item => cantidades[item.id] !== String(item.cantidad)));
    lock.current = true; setDescartando(true);
    try { if (!dirty || await request({ title: 'Descartar cambios de la cotización', confirmLabel: 'Volver al listado', body: <p>La cotización aún no se ha guardado. Si vuelves al listado se descartarán los datos ingresados.</p> })) onCancelar?.(); }
    finally { lock.current = false; setDescartando(false); }
  }
  function revisar() {
    if (lock.current || cargando || revision) return;
    setError('');
    if (!proveedor || !numero.trim() || !fecha) { setError('Completa proveedor, número y fecha.'); return; }
    if (prioridad !== 'NORMAL' && !motivo.trim()) { setError('Indica el motivo de la prioridad seleccionada.'); return; }
    if (!detalles.length || detalles.some(item => !cantidades[item.id]?.trim() || !Number.isFinite(Number(cantidades[item.id])) || Number(cantidades[item.id]) <= 0 || Number(cantidades[item.id]) > Number(item.cantidad) || precios[item.id] === undefined || !precios[item.id].trim() || !Number.isFinite(Number(precios[item.id])) || Number(precios[item.id]) < 0)) { setError('Revisa cantidades y precios de todos los productos. La cantidad no puede superar lo requerido y el precio no puede ser negativo.'); return; }
    if (!form.current?.checkValidity()) { setError('Revisa las unidades, la precisión de cantidades y precios y los campos obligatorios.'); return; }
    setRevision({ proveedor: Number(proveedor), numero: numero.trim(), fecha, moneda, prioridad, motivo: motivo.trim(), observacion: observacion.trim(), lineas: detalles.map(item => ({ item, cantidad: cantidades[item.id], precio: precios[item.id] })), total });
  }
  async function guardar() {
    if (!revision || lock.current) return;
    lock.current = true; setProcesando(true); setError('');
    try {
      const result: unknown = await crearCotizacion(requerimientoId, { proveedor_id: revision.proveedor, numero: revision.numero, fecha: revision.fecha, moneda: revision.moneda, prioridad: revision.prioridad, motivo_prioridad: revision.prioridad === 'NORMAL' ? null : revision.motivo, observacion: revision.observacion || null,
        detalles: revision.lineas.map(linea => ({ requerimiento_detalle_id: linea.item.id, cantidad: Number(linea.cantidad), precio_unitario: Number(linea.precio) })) });
      const id = result && typeof result === 'object' && 'id' in result && typeof result.id === 'number' && Number.isSafeInteger(result.id) && result.id !== 0 ? result.id : undefined;
      onCreada?.(id);
    } catch (e) { setError(mensajeApi(e)); }
    finally { lock.current = false; setProcesando(false); }
  }
  return <section className="nueva-cotizacion-card" aria-busy={procesando}>
    {dialog}
    <header className="cot-new-header"><div><h2 tabIndex={-1}>Nueva cotización</h2><p>Requerimiento: <strong>{codigoReq || `#${requerimientoId}`}</strong></p></div><button type="button" className="erp-button" disabled={procesando || descartando || revision !== null} onClick={() => void volver()}>Volver al listado</button></header>
    {error && !revision && <div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="Revisa la cotización" description={error} /></div>}
    {cargando ? <ErpState kind="loading" title="Cargando proveedores y requerimiento…" /> : errorCarga ? <ErpState kind="error" title="No se pudo cargar el formulario" description={errorCarga} onRetry={() => { setErrorCarga(''); setCargando(true); setVersion(value => value + 1); }} /> : !detalles.length ? <ErpState kind="empty" title="Sin productos para cotizar" /> : <form ref={form} noValidate onSubmit={e => { e.preventDefault(); revisar(); }}>
      <fieldset className="cot-new-fields" disabled={procesando || descartando || revision !== null}><legend className="sr-only">Cotización del requerimiento {codigoReq}</legend>
        <ErpFormSection title="01 — Datos de cotización" description={`Propuesta del proveedor para ${codigoReq}.`}><div className="nueva-cotizacion-grid">
          <ErpField label="Proveedor" required><select value={proveedor} onChange={e => setProveedor(e.target.value)}><option value="">Seleccionar proveedor</option>{proveedores.map(item => <option key={item.id} value={item.id}>{item.razon_social}</option>)}</select></ErpField>
          <ErpField label="Número de cotización" required><input maxLength={80} value={numero} onChange={e => setNumero(e.target.value)} /></ErpField>
          <ErpField label="Fecha de cotización" required><input type="date" value={fecha} onChange={e => setFecha(e.target.value)} /></ErpField>
          <ErpField label="Moneda" required><select value={moneda} onChange={e => setMoneda(e.target.value)}><option value="PEN">PEN · Soles</option><option value="USD">USD · Dólares</option></select></ErpField>
          <ErpField label="Prioridad" required><select value={prioridad} onChange={e => setPrioridad(e.target.value)}><option value="NORMAL">Normal</option><option value="IMPORTANTE">Importante</option><option value="URGENTE">Urgente</option></select></ErpField>
          {prioridad !== 'NORMAL' && <ErpField label="Motivo de prioridad" required><textarea maxLength={2000} value={motivo} onChange={e => setMotivo(e.target.value)} /></ErpField>}
        </div></ErpFormSection>
        <ErpFormSection title="02 — Productos y precios" description="Todos los productos del requerimiento. La cantidad ofrecida no puede superar la solicitada.">
          <div className="erp-table-scroll" role="region" aria-label="Productos y precios de la cotización" tabIndex={0}><table className="erp-table cot-price-table"><caption>Materiales de {codigoReq}</caption><thead><tr><th scope="col">Producto</th><th scope="col">Unidad</th><th scope="col">Solicitada</th><th scope="col">Ofrecida</th><th scope="col">Precio unitario {moneda}</th><th scope="col">Subtotal {moneda}</th></tr></thead><tbody>{detalles.map(item => <tr key={item.id}><td><strong>{item.producto_codigo}</strong><span>{item.descripcion_snapshot}</span></td><td>{item.unidad_snapshot}</td><td>{formatearCantidad(item.cantidad)}</td><td><ErpField label={`Cantidad de ${item.descripcion_snapshot}`} required><input type="number" min={esUnidadEntera(item.unidad_snapshot) ? '1' : '0.0001'} max={String(item.cantidad)} step={esUnidadEntera(item.unidad_snapshot) ? '1' : '0.0001'} value={cantidades[item.id] ?? ''} onChange={e => setCantidades(actual => ({ ...actual, [item.id]: e.target.value }))} /></ErpField></td><td><ErpField label={`Precio de ${item.descripcion_snapshot}`} required><input type="number" min="0" step="0.000001" value={precios[item.id] ?? ''} onChange={e => setPrecios(actual => ({ ...actual, [item.id]: e.target.value }))} /></ErpField></td><td className="cot-money">{importe((Number(cantidades[item.id]) || 0) * (Number(precios[item.id]) || 0))}</td></tr>)}</tbody></table></div>
        </ErpFormSection>
        <ErpFormSection title="03 — Observaciones y revisión" description="El importe definitivo lo calcula el servidor."><ErpField label="Observación" hint="Opcional."><textarea maxLength={2000} rows={2} value={observacion} onChange={e => setObservacion(e.target.value)} /></ErpField></ErpFormSection>
      </fieldset>
      <div className="cot-sticky"><span>Moneda <strong>{moneda}</strong></span><span>Total estimado <strong>{importe(total)}</strong></span><button ref={review} type="submit" className="erp-button erp-button-primary" disabled={procesando || descartando || revision !== null}>Revisar cotización</button></div>
    </form>}
    <ErpConfirmationDialog open={revision !== null} title="Revisar cotización" destructive={false} busy={procesando} cancelLabel="Volver a editar" confirmLabel="Registrar cotización" onConfirm={() => void guardar()} onCancel={() => { if (!lock.current) { setRevision(null); setError(''); requestAnimationFrame(() => review.current?.focus({ preventScroll: true })); } }}>
      {revision && <div className="cot-create-review"><p><strong>{proveedores.find(item => item.id === revision.proveedor)?.razon_social}</strong> · {revision.numero} · {revision.fecha}</p><p>{codigoReq} · {revision.moneda} · {revision.prioridad}</p>{revision.motivo && <p>Motivo: {revision.motivo}</p>}<ul>{revision.lineas.map(linea => <li key={linea.item.id}>{linea.item.descripcion_snapshot}: {linea.cantidad} {linea.item.unidad_snapshot} × {linea.precio} {revision.moneda} = {importe(Number(linea.cantidad) * Number(linea.precio), revision.moneda)}</li>)}</ul><p>Observación: {revision.observacion || 'Sin observaciones'}</p><p>Total estimado: <strong>{importe(revision.total, revision.moneda)}</strong>. El importe definitivo lo calcula el servidor.</p><p>Registrar, adjuntar documento y enviar a revisión son operaciones independientes.</p>{error && <ErpState kind="error" title="No se pudo registrar" description={error} />}{procesando && <p role="status">Registrando cotización…</p>}</div>}
    </ErpConfirmationDialog>
  </section>;
}
