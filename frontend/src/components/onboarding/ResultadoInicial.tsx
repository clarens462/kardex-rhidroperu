import { Link } from 'react-router-dom';
import type { LoteInicial } from '../../api/onboardingProductos';
import { ErpDataTable } from '../erp/ErpDataTable';
import { MetricasIniciales } from './RevisionInicial';

export function ResultadoInicial({ lote }: { lote: LoteInicial }) {
  const opening = lote.estado === 'COMPLETADO';
  const movements = new Set(lote.apertura.map(r => r.movimiento_id).filter(id => id !== undefined));
  const lots = new Set(lote.apertura.map(r => r.lote_id).filter(id => id !== undefined));
  return <>
    <p className="wizard-callout" role="status">{opening ? 'Los productos y sus cantidades iniciales están registrados. Puedes consultar el inventario y sus movimientos.' : 'Tu catálogo está registrado. No se ingresaron cantidades iniciales.'}</p>
    <MetricasIniciales values={[
      ['Productos creados', lote.productos.filter(r => r.accion === 'CREAR').length],
      ['Existentes vinculados', lote.productos.filter(r => r.accion === 'EXISTENTE').length],
      ['Existencias confirmadas', lote.apertura.length], ['Almacenes con apertura', new Set(lote.apertura.map(r => r.almacen_codigo)).size],
    ]} />
    <details className="wizard-result-detail"><summary>Ver productos registrados ({lote.productos.length})</summary>
      <ErpDataTable rows={lote.productos} rowKey={r => r.fila} caption="Resultado del catálogo" columns={[
        { key: 'codigo', label: 'Código', render: r => r.codigo }, { key: 'id', label: 'Producto', render: r => r.id === undefined ? '—' : '#' + r.id },
        { key: 'accion', label: 'Resultado', render: r => r.accion === 'CREAR' ? 'Creado' : 'Existente vinculado' },
      ]} /></details>
    {opening && <><p>{movements.size} movimientos APERTURA registrados · {lots.size} lotes FIFO generados.</p>
      <details className="wizard-result-detail"><summary>Ver existencias y trazabilidad</summary><ErpDataTable rows={lote.apertura} rowKey={r => r.fila} caption="Apertura confirmada" columns={[
        { key: 'codigo', label: 'Producto', render: r => r.codigo }, { key: 'almacen', label: 'Almacén', render: r => r.almacen_codigo },
        { key: 'cantidad', label: 'Cantidad', render: r => r.cantidad }, { key: 'valor', label: 'Valor', render: r => r.valor },
        { key: 'movimiento', label: 'Movimiento', render: r => r.movimiento_id === undefined ? '—' : '#' + r.movimiento_id },
        { key: 'lote', label: 'Lote FIFO', render: r => r.lote_id === undefined ? '—' : '#' + r.lote_id },
      ]} /></details><p className="wizard-help">Una apertura confirmada conserva su historial y no admite anulación genérica. Cualquier corrección requiere una revisión autorizada de inventario.</p></>}
    <nav className="wizard-result-actions" aria-label="Consultar resultados"><Link className="erp-button erp-button-primary" to="/almacen/stock">Ir a Stock</Link><Link className="erp-button" to="/almacen/compras">Ir a Compras</Link><Link className="erp-button" to="/almacen/movimientos">Ver Movimientos</Link></nav>
  </>;
}
