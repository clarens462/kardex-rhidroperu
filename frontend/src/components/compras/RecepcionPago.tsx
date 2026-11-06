import { useRef, useState } from 'react';
import { recibirCompraDesdePago } from '../../api/compras';
import { mensajeApi } from '../../api/client';
import { ErpField, ErpFormActions } from '../erp/ErpForm';
import { ErpState } from '../erp/ErpFeedback';
import { ErpTaskDialog } from '../erp/ErpTaskDialog';
import { ErpDataTable } from '../erp/ErpDataTable';
import { esUnidadEntera, formatearCantidad } from '../../utils/cantidades';
import { AdjuntosOperativos } from '../AdjuntosOperativos';
import type { RecepcionRegistrada } from '../../api/ordenesCompra';

export function RecepcionPago({ pagoId, almacen, detalles, onClose, onReceived }: { pagoId: number; almacen: string; detalles: { id: number; descripcion: string; unidad: string; cantidad: string | number; recibida: string | number; reservada: string | number; pendiente: string | number }[]; onClose: () => void; onReceived: (mensaje: string) => void }) {
  const today = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  const [fecha, setFecha] = useState(today), [tipo, setTipo] = useState('FACTURA'), [numero, setNumero] = useState(''), [pendiente, setPendiente] = useState(false), [motivo, setMotivo] = useState('');
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const [cantidades, setCantidades] = useState<Record<number, string>>({}), [observacion, setObservacion] = useState('');
  const [clave] = useState(() => crypto.randomUUID());
  const parcial = detalles.some(item => Number(cantidades[item.id] || 0) < Number(item.pendiente));
  const aceptadas = detalles.filter(item => Number(cantidades[item.id] || 0) > 0);
  const lock = useRef(false);
  async function recibir() {
    if (lock.current || !aceptadas.length) return;
    lock.current = true; setBusy(true); setError('');
    try {
      const result = await recibirCompraDesdePago(pagoId, { fecha, documento_pendiente: pendiente, tipo_documento: pendiente ? null : tipo.trim(), numero_documento: pendiente ? null : numero.trim(), motivo_factura_pendiente: pendiente ? motivo.trim() : null, observacion: observacion.trim() || null, clave_idempotencia: clave, detalles: aceptadas.map(item => ({ pago_detalle_id: item.id, cantidad: cantidades[item.id] })) });
      onReceived('inventario_codigo' in result ? `${result.mensaje} El stock aún no se ha modificado.` : `Recepción registrada en ${result.almacen_codigo}. Movimiento ${result.movimiento_id}; stock actualizado.`);
    } catch (e) { setError(mensajeApi(e)); }
    finally { lock.current = false; setBusy(false); }
  }
  return <ErpTaskDialog wide title="Recibir compra pagada" description={`Indica solo las cantidades físicamente aceptadas en ${almacen}. Lo faltante queda pendiente; registrar una recepción no modifica el pago.`} busy={busy} dirty={fecha !== today || tipo !== 'FACTURA' || !!numero || pendiente || !!motivo || !!observacion || Object.values(cantidades).some(Boolean)} discardDescription="Se descartarán las ediciones pendientes. Cerrar no anula recepciones ya registradas; se conservan en el historial del pago." onClose={onClose}>
    {error && <ErpState kind="error" title="No se pudo registrar la recepción" description={error} />}
    <form onSubmit={e => { e.preventDefault(); void recibir(); }}>
    <ErpDataTable paginado={false} rows={detalles} rowKey={item => item.id} caption="Cantidades pagadas y recepción física" mobileActionKey="aceptada" mobileSummary={item => <><strong>{item.descripcion}</strong><span>Pagado: {formatearCantidad(item.cantidad)} {item.unidad}</span><span>Recibido: {formatearCantidad(item.recibida)} · En inventario: {formatearCantidad(item.reservada)} · Saldo: {formatearCantidad(item.pendiente)}</span></>} columns={[
      { key: 'producto', label: 'Producto', render: item => item.descripcion },
      { key: 'cantidad', label: 'Pagado', render: item => `${formatearCantidad(item.cantidad)} ${item.unidad}` },
      { key: 'recibida', label: 'Recibido', render: item => formatearCantidad(item.recibida) },
      { key: 'reservada', label: 'En inventario físico', render: item => formatearCantidad(item.reservada) },
      { key: 'pendiente', label: 'Saldo recibible', render: item => formatearCantidad(item.pendiente) },
      { key: 'aceptada', label: 'Aceptado ahora', render: item => <ErpField label={`Cantidad aceptada · ${item.descripcion}`}><input type="number" disabled={busy || Number(item.pendiente) <= 0} min="0" max={String(item.pendiente)} step={esUnidadEntera(item.unidad) ? '1' : '0.01'} placeholder="0" value={cantidades[item.id] ?? ''} onChange={e => setCantidades(actual => ({ ...actual, [item.id]: e.target.value }))} /></ErpField> },
    ]} />
    <fieldset disabled={busy} className="ordenes-selector"><legend className="sr-only">Datos de recepción</legend>
      <ErpField label="Fecha de recepción" required><input required type="date" value={fecha} onChange={e => setFecha(e.target.value)} /></ErpField>
      <label><input type="checkbox" checked={pendiente} onChange={e => setPendiente(e.target.checked)} /> Documento del proveedor pendiente</label>
      {pendiente ? <ErpField label="Motivo del documento pendiente" required><input required maxLength={2000} value={motivo} onChange={e => setMotivo(e.target.value)} /></ErpField> : <>
        <ErpField label="Tipo de documento" required><input required maxLength={30} value={tipo} onChange={e => setTipo(e.target.value)} /></ErpField>
        <ErpField label="Número de documento" required><input required maxLength={60} value={numero} onChange={e => setNumero(e.target.value)} /></ErpField>
      </>}
      <ErpField label={parcial ? 'Motivo de recepción parcial, faltante, daño o rechazo' : 'Observación de recepción'} required={parcial}><textarea required={parcial} minLength={parcial ? 3 : undefined} maxLength={2000} rows={2} value={observacion} onChange={e => setObservacion(e.target.value)} /></ErpField>
    </fieldset>
      <ErpFormActions><button type="submit" disabled={busy || !aceptadas.length} className="erp-button erp-button-primary">{busy ? 'Registrando…' : 'Confirmar recepción'}</button></ErpFormActions>
    </form>
  </ErpTaskDialog>;
}

export function HistorialRecepcionPago({ items, descripcion, puedeAdjuntar }: { items: RecepcionRegistrada[]; descripcion: (id: number) => string; puedeAdjuntar: boolean }) {
  if (!items.length) return <span>Sin recepción registrada</span>;
  return <details><summary>Historial de recepción ({items.length})</summary>{items.map(item => <section key={item.id}>
    <p>{item.fecha} · {item.numero_documento || 'Documento pendiente'} · {item.estado.replaceAll('_', ' ')}</p>
    <ul>{item.detalles.map(d => <li key={d.pago_detalle_id}>{descripcion(d.cotizacion_detalle_id)}: {formatearCantidad(d.cantidad)}</li>)}</ul>
    {item.observacion && <p>{item.observacion}</p>}
    {item.movimiento_id && puedeAdjuntar && <AdjuntosOperativos entidad="compras" id={item.movimiento_id} nombre={`Recepción ${item.numero_documento || item.fecha}`} />}
  </section>)}</details>;
}
