import { useEffect, useRef, useState } from 'react';
import { mensajeApi } from '../../api/client';
import { obtenerPagosOrden, registrarPagoOrden } from '../../api/ordenesCompra';
import type { PagosOrdenResumen } from '../../api/ordenesCompra';
import type { OrdenCompra } from '../../types/ordenCompra';
import { formatearCantidad } from '../../utils/cantidades';
import { ErpDataTable } from '../erp/ErpDataTable';
import { ErpField, ErpFormSection } from '../erp/ErpForm';
import { ErpState, ErpStatusBadge } from '../erp/ErpFeedback';
import { RecepcionPago, HistorialRecepcionPago } from './RecepcionPago';
import { useModulosOrganizacion } from '../../hooks/useModulosOrganizacion';

const MEDIOS = ['TRANSFERENCIA', 'DEPOSITO', 'CHEQUE', 'EFECTIVO'];
const hoy = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const importe = (valor: string | number, moneda: string) => { try { return new Intl.NumberFormat('es-PE', { style: 'currency', currency: moneda }).format(Number(valor)); } catch { return `${moneda} ${valor}`; } };

/** Pagos reales de la orden (POST /api/ordenes-compra/{id}/pagos); el servidor valida cantidades, saldo y comprobante. */
export function PagosOrden({ orden }: { orden: OrdenCompra }) {
  const modulos = useModulosOrganizacion();
  const [resumen, setResumen] = useState<PagosOrdenResumen | null>(null), [error, setError] = useState(''), [mensaje, setMensaje] = useState(''), [busy, setBusy] = useState(false);
  const [fecha, setFecha] = useState(hoy), [medio, setMedio] = useState(MEDIOS[0]), [operacion, setOperacion] = useState(''), [archivo, setArchivo] = useState<File | null>(null), [formulario, setFormulario] = useState(0);
  const [cantidades, setCantidades] = useState<Record<number, string>>({});
  const lock = useRef(false);
  const [recibiendo, setRecibiendo] = useState<number | null>(null);
  async function cargar() {
    const datos = await obtenerPagosOrden(orden.id);
    setResumen(datos);
    // Sin pagos previos la propuesta es la orden completa; con pagos parciales el usuario indica lo que paga ahora.
    setCantidades(Object.fromEntries(orden.detalles.map(item => [item.cotizacion_detalle_id, datos.pagos.length ? '' : String(item.cantidad_ordenada)])));
  }
  useEffect(() => { let activo = true; void obtenerPagosOrden(orden.id).then(datos => { if (!activo) return; setResumen(datos); setCantidades(Object.fromEntries(orden.detalles.map(item => [item.cotizacion_detalle_id, datos.pagos.length ? '' : String(item.cantidad_ordenada)]))); }).catch(e => { if (activo) setError(mensajeApi(e)); }); return () => { activo = false; }; }, [orden]);
  async function registrar() {
    if (lock.current || !archivo) return;
    const detalles = orden.detalles.map(item => ({ cotizacion_detalle_id: item.cotizacion_detalle_id, cantidad: Number(cantidades[item.cotizacion_detalle_id] || 0) })).filter(item => item.cantidad > 0);
    if (!detalles.length) { setError('Indica la cantidad que se paga en al menos un producto.'); return; }
    lock.current = true; setBusy(true); setError(''); setMensaje('');
    try {
      await registrarPagoOrden(orden.id, { fecha, medio_pago: medio, numero_operacion: operacion.trim(), observacion: null, detalles, archivo });
      await cargar(); setOperacion(''); setArchivo(null); setFormulario(v => v + 1); setMensaje('Pago registrado. El saldo se actualizó.');
    } catch (e) { setError(mensajeApi(e)); }
    finally { lock.current = false; setBusy(false); }
  }
  const pagable = orden.es_actual && orden.estado === 'ACEPTADA_PROVEEDOR' && resumen?.estado_pago !== 'PAGADA';
  if (!resumen) return error ? <ErpState kind="error" title="No se pudieron consultar los pagos" description={error} /> : null;
  return <section className="ordenes-pagos" aria-label="Pagos de la orden">
    <ErpFormSection title="Pagos" description="Registro del pago realizado. No conecta con bancos ni contabilidad.">
      <dl className="ordenes-resumen">
        <div><dt>Total</dt><dd>{importe(resumen.total_oc, resumen.moneda)}</dd></div>
        <div><dt>Pagado</dt><dd>{importe(resumen.importe_pagado, resumen.moneda)}</dd></div>
        <div><dt>Saldo</dt><dd>{importe(resumen.saldo_pendiente, resumen.moneda)}</dd></div>
        <div><dt>Estado</dt><dd><ErpStatusBadge tone={resumen.estado_pago === 'PAGADA' ? 'success' : resumen.estado_pago === 'PAGO_PARCIAL' ? 'warning' : 'neutral'}>{resumen.estado_pago.replaceAll('_', ' ')}</ErpStatusBadge></dd></div>
      </dl>
      {resumen.pagos.length > 0 && <ErpDataTable rows={resumen.pagos} rowKey={item => item.id} caption="Pagos registrados" columns={[
        { key: 'fecha', label: 'Fecha', render: item => item.fecha }, { key: 'medio', label: 'Medio', render: item => item.medio_pago },
        { key: 'operacion', label: 'N.° de operación', render: item => item.numero_operacion ?? '—' }, { key: 'monto', label: 'Importe', render: item => importe(item.monto, resumen.moneda) },
        { key: 'recepcion', label: 'Recepción', render: item => <>
          {item.recepcion_completa && <ErpStatusBadge tone="success">Recibido</ErpStatusBadge>}
          {item.detalles_pagados.some(d => Number(d.cantidad_reservada) > 0) && <p>Hay cantidades pendientes por inventario físico.</p>}
          {resumen.recepcion_permitida && item.recepcion_habilitada && item.estado !== 'ANULADO' && <button type="button" className="erp-button" disabled={busy} onClick={() => setRecibiendo(item.id)}>Recibir compra</button>}
          <HistorialRecepcionPago items={item.recepciones} descripcion={id => orden.detalles.find(d => d.cotizacion_detalle_id === id)?.descripcion ?? 'Producto de la orden'} puedeAdjuntar={resumen.recepcion_permitida && modulos?.adjuntos === true} />
        </> },
      ]} />}
      {error && <ErpState kind="error" title="Revisa el pago" description={error} />}
      {mensaje && <p role="status" className="ordenes-feedback">{mensaje}</p>}
      {recibiendo !== null && <RecepcionPago pagoId={recibiendo} almacen={orden.almacen_destino_codigo} detalles={(resumen.pagos.find(p => p.id === recibiendo)?.detalles_pagados ?? []).map(item => { const linea = orden.detalles.find(d => d.cotizacion_detalle_id === item.cotizacion_detalle_id); return { id: item.id, descripcion: linea?.descripcion ?? 'Producto no disponible en esta orden', unidad: linea?.unidad ?? '', cantidad: item.cantidad, recibida: item.cantidad_recibida, reservada: item.cantidad_reservada, pendiente: item.cantidad_pendiente }; })} onClose={() => setRecibiendo(null)} onReceived={texto => { setRecibiendo(null); setMensaje(texto); setBusy(true); void obtenerPagosOrden(orden.id).then(setResumen).catch(e => { setError(mensajeApi(e)); setResumen(null); }).finally(() => setBusy(false)); }} />}
      {!pagable ? orden.estado !== 'ACEPTADA_PROVEEDOR' && <p>Los pagos se registran cuando el proveedor acepta la orden.</p> :
        <form key={formulario} onSubmit={e => { e.preventDefault(); void registrar(); }}>
          <fieldset disabled={busy}><legend className="sr-only">Registrar pago</legend>
            <div className="ordenes-selector">
              <ErpField label="Fecha" required><input type="date" required value={fecha} onChange={e => setFecha(e.target.value)} /></ErpField>
              <ErpField label="Medio de pago" required><select value={medio} onChange={e => setMedio(e.target.value)}>{MEDIOS.map(item => <option key={item}>{item}</option>)}</select></ErpField>
              <ErpField label="N.° de operación" required><input required maxLength={100} value={operacion} onChange={e => setOperacion(e.target.value)} /></ErpField>
              <ErpField label="Comprobante" required hint="PDF, JPG o PNG. Máximo 20 MB."><input type="file" required accept=".pdf,.jpg,.jpeg,.png" onChange={e => setArchivo(e.target.files?.[0] ?? null)} /></ErpField>
            </div>
            <ErpDataTable rows={orden.detalles} rowKey={item => item.id} caption="Cantidades que se pagan" columns={[
              { key: 'producto', label: 'Producto', render: item => item.descripcion },
              { key: 'orden', label: 'En la orden', render: item => `${formatearCantidad(item.cantidad_ordenada)} ${item.unidad}` },
              { key: 'pago', label: 'Se paga ahora', render: item => <ErpField label={`Cantidad que se paga · ${item.descripcion}`}><input type="number" min="0" step="0.0001" value={cantidades[item.cotizacion_detalle_id] ?? ''} onChange={e => setCantidades(actual => ({ ...actual, [item.cotizacion_detalle_id]: e.target.value }))} /></ErpField> },
            ]} />
            <div className="ordenes-selector"><button type="submit" className="erp-button erp-button-primary">{busy ? 'Registrando…' : 'Registrar pago'}</button></div>
          </fieldset>
        </form>}
    </ErpFormSection>
  </section>;
}
