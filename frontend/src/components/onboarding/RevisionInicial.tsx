import type { ErrorFila, ExistenciaInicial, LoteInicial } from '../../api/onboardingProductos';
import { ErpDataTable } from '../erp/ErpDataTable';
import { ErpStatusBadge } from '../erp/ErpFeedback';
import { productosConfirmados } from './wizardModel';

export type TabInicial = 'productos' | 'existencias' | 'errores';
export function ErroresIniciales({ rows }: { rows: ErrorFila[] }) {
  const sheets = [...new Set(rows.map(r => r.hoja))];
  return <div className="wizard-errors">{sheets.map(sheet => <section key={sheet}><h3>{sheet}</h3>
    <ErpDataTable rows={rows.filter(r => r.hoja === sheet)} rowKey={r => `${r.hoja}:${r.fila}:${r.mensaje}`} caption={`Observaciones de ${sheet}`} columns={[
      { key: 'fila', label: 'Fila Excel', render: r => r.fila },
      { key: 'campo', label: 'Campo', render: r => r.campo ?? r.hoja },
      { key: 'mensaje', label: 'Qué debes corregir', render: r => <><strong>Requiere corrección: </strong>{r.mensaje} {r.correccion}</> },
    ]} /></section>)}<p>Corrige las hojas y filas indicadas en tu Excel, vuelve a Plantilla Excel y valida la versión corregida. El archivo no se modifica automáticamente.</p></div>;
}
export function TablaExistenciasIniciales({ rows, caption = 'Vista previa de existencias' }: { rows: ExistenciaInicial[]; caption?: string }) {
  return <ErpDataTable rows={rows} rowKey={r => r.fila} caption={caption} columns={[
    { key: 'fila', label: 'Fila Excel', render: r => r.fila },
    { key: 'codigo', label: 'Producto', render: r => r.codigo },
    { key: 'almacen', label: 'Almacén', render: r => r.almacen_codigo },
    { key: 'unidad', label: 'Unidad', render: r => r.unidad },
    { key: 'cantidad', label: 'Cantidad inicial', render: r => r.cantidad },
    { key: 'costo', label: 'Costo unitario', render: r => r.costo_unitario },
    { key: 'fecha', label: 'Fecha', render: r => r.fecha },
    { key: 'valor', label: 'Valor', render: r => r.valor },
  ]} />;
}
export function MetricasIniciales({ values }: { values: Array<[string, string | number]> }) {
  return <dl className="wizard-metrics">{values.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>;
}
export function RevisionInicial({ lote, tab, onTab }: { lote: LoteInicial; tab: TabInicial; onTab: (tab: TabInicial) => void }) {
  const validation = lote.validacion;
  const errors = [...(validation?.errores_productos ?? []), ...(validation?.errores_existencias ?? [])];
  const confirmed = productosConfirmados(lote);
  const products = confirmed ? lote.productos.map(r => ({ ...validation?.productos.find(p => p.fila === r.fila), ...r })) : validation?.productos ?? [];
  const rows = [...products.map(r => ({ ...r, corregir: false })), ...(validation?.errores_productos ?? []).map(r => ({ fila: r.fila, codigo: '—', descripcion: 'Consulta el detalle en Errores', unidad: '—', marca: null, accion: '', corregir: true }))];
  return <>
    <MetricasIniciales values={[
      ['Productos detectados', rows.length], ['Productos nuevos', products.filter(r => r.accion === 'CREAR').length],
      ['Productos existentes', products.filter(r => r.accion === 'EXISTENTE').length], ['Errores de validación', errors.length],
    ]} />
    {errors.length > 0 && <p className="wizard-callout" role="status">Hay {errors.length} observaciones. Revisa la pestaña Errores. Los errores de existencias no impiden registrar un catálogo de productos válido.</p>}
    <div className="wizard-tabs" role="tablist" aria-label="Revisión del archivo" onKeyDown={e => {
      if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
      e.preventDefault(); const tabs: TabInicial[] = ['productos', 'existencias', 'errores'];
      const index = tabs.indexOf(tab);
      const next = e.key === 'Home' ? 0 : e.key === 'End' ? 2 : (index + (e.key === 'ArrowRight' ? 1 : -1) + 3) % 3;
      onTab(tabs[next]); document.getElementById('wizard-tab-' + tabs[next])?.focus();
    }}>{([['productos', 'Productos'], ['existencias', 'Existencias'], ['errores', `Errores (${errors.length})`]] as const).map(([key, label]) => <button type="button" key={key} role="tab" id={'wizard-tab-' + key} aria-controls={'wizard-panel-' + key} aria-selected={tab === key} tabIndex={tab === key ? 0 : -1} onClick={() => onTab(key)}>{label}</button>)}</div>
    <div role="tabpanel" id={'wizard-panel-' + tab} aria-labelledby={'wizard-tab-' + tab} tabIndex={0}>
      {tab === 'productos' && <ErpDataTable rows={rows} rowKey={r => r.fila} caption={confirmed ? 'Productos confirmados' : 'Productos propuestos'} columns={[
        { key: 'fila', label: 'Fila Excel', render: r => r.fila }, { key: 'codigo', label: 'Código', render: r => <>{r.codigo}{'codigo_generado' in r && r.codigo_generado && <small> · Propuesto automáticamente</small>}</> },
        { key: 'descripcion', label: 'Descripción', render: r => r.descripcion ?? '—' }, { key: 'unidad', label: 'Unidad', render: r => r.unidad ?? '—' },
        { key: 'marca', label: 'Marca', render: r => r.marca ?? '—' },
        { key: 'accion', label: confirmed ? 'Resultado confirmado' : 'Resultado propuesto', render: r => <ErpStatusBadge tone={r.corregir ? 'warning' : 'neutral'}>{r.corregir ? 'Requiere corrección' : r.accion === 'CREAR' ? confirmed ? 'Creado' : 'Crear' : confirmed ? 'Existente vinculado' : 'Vincular existente'}</ErpStatusBadge> },
      ]} />}
      {tab === 'existencias' && <><p className="wizard-help">Vista previa informativa. Esta revisión todavía no confirma cantidades de inventario.</p><TablaExistenciasIniciales rows={validation?.existencias ?? []} /></>}
      {tab === 'errores' && (errors.length ? <ErroresIniciales rows={errors} /> : <p className="wizard-callout">Sin errores de validación en la información disponible.</p>)}
    </div>
    {confirmed ? <p className="wizard-callout">El servidor ya confirmó estos productos. Puedes consultar el inventario o el resultado sin volver a registrarlos.</p> : <p>Esta operación registrará productos en el catálogo, pero no generará existencias.</p>}
  </>;
}
