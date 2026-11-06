import { useRef, useState } from 'react';
import { recibirCompraDesdePago } from '../../api/compras';
import { mensajeApi } from '../../api/client';
import { ErpField, ErpFormActions } from '../erp/ErpForm';
import { ErpState } from '../erp/ErpFeedback';
import { ErpTaskDialog } from '../erp/ErpTaskDialog';
import { ErpDataTable } from '../erp/ErpDataTable';
import { formatearCantidad } from '../../utils/cantidades';

export function RecepcionPago({ pagoId, almacen, detalles, onClose, onReceived }: { pagoId: number; almacen: string; detalles: { id: number; descripcion: string; unidad: string; cantidad: string | number }[]; onClose: () => void; onReceived: (mensaje: string) => void }) {
  const today = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  const [fecha, setFecha] = useState(today), [tipo, setTipo] = useState('FACTURA'), [numero, setNumero] = useState(''), [pendiente, setPendiente] = useState(false), [motivo, setMotivo] = useState('');
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const lock = useRef(false);
  async function recibir() {
    if (lock.current) return;
    lock.current = true; setBusy(true); setError('');
    try {
      const result = await recibirCompraDesdePago(pagoId, { fecha, documento_pendiente: pendiente, tipo_documento: pendiente ? null : tipo.trim(), numero_documento: pendiente ? null : numero.trim(), motivo_factura_pendiente: pendiente ? motivo.trim() : null });
      onReceived('inventario_codigo' in result ? `${result.mensaje} El stock aún no se ha modificado.` : `Recepción registrada en ${result.almacen_codigo}. Movimiento ${result.movimiento_id}; stock actualizado.`);
    } catch (e) { setError(mensajeApi(e)); }
    finally { lock.current = false; setBusy(false); }
  }
  return <ErpTaskDialog title="Recibir compra pagada" description={`Se recibirán los productos y cantidades de este pago en ${almacen}, conforme a la orden. Revisa la fecha y el documento de ingreso.`} busy={busy} dirty={fecha !== today || tipo !== 'FACTURA' || !!numero || pendiente || !!motivo} onClose={onClose}>
    {error && <ErpState kind="error" title="No se pudo registrar la recepción" description={error} />}
    <ErpDataTable paginado={false} rows={detalles} rowKey={item => item.id} caption="Productos y cantidades que se reciben de este pago" columns={[
      { key: 'producto', label: 'Producto', render: item => item.descripcion },
      { key: 'cantidad', label: 'Cantidad', render: item => `${formatearCantidad(item.cantidad)} ${item.unidad}` },
    ]} />
    <form onSubmit={e => { e.preventDefault(); void recibir(); }}><fieldset disabled={busy} className="ordenes-selector"><legend className="sr-only">Datos de recepción</legend>
      <ErpField label="Fecha de recepción" required><input required type="date" value={fecha} onChange={e => setFecha(e.target.value)} /></ErpField>
      <label><input type="checkbox" checked={pendiente} onChange={e => setPendiente(e.target.checked)} /> Documento del proveedor pendiente</label>
      {pendiente ? <ErpField label="Motivo del documento pendiente" required><input required maxLength={2000} value={motivo} onChange={e => setMotivo(e.target.value)} /></ErpField> : <>
        <ErpField label="Tipo de documento" required><input required maxLength={30} value={tipo} onChange={e => setTipo(e.target.value)} /></ErpField>
        <ErpField label="Número de documento" required><input required maxLength={60} value={numero} onChange={e => setNumero(e.target.value)} /></ErpField>
      </>}
      <ErpFormActions><button type="submit" disabled={!detalles.length} className="erp-button erp-button-primary">{busy ? 'Registrando…' : 'Confirmar recepción'}</button></ErpFormActions>
    </fieldset></form>
  </ErpTaskDialog>;
}
