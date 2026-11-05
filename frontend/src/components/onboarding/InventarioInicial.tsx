import type { CatalogosIniciales, LoteInicial } from '../../api/onboardingProductos';
import { ErpField } from '../erp/ErpForm';
import { ErroresIniciales, MetricasIniciales, TablaExistenciasIniciales } from './RevisionInicial';
import { importeInicial, sumarValoresIniciales } from './wizardModel';

export function InventarioInicial({ lote, catalogos, motivo, cero, busy, onMotivo, onCero }: {
  lote: LoteInicial; catalogos: CatalogosIniciales; motivo: string; cero: boolean; busy: boolean;
  onMotivo: (value: string) => void; onCero: (value: boolean) => void;
}) {
  const validation = lote.validacion;
  if (lote.estado === 'COMPLETADO') return <p className="wizard-callout">El servidor ya confirmó el inventario de este archivo. Consulta los movimientos y lotes en Resultado.</p>;
  const rows = validation?.existencias ?? [], summaries = validation?.resumen ?? [];
  const errors = validation?.errores_existencias ?? [];
  return <>
    <p>Los productos ya están registrados. Ahora puedes ingresar sus cantidades iniciales o continuar sin hacerlo.</p>
    <MetricasIniciales values={[
      ['Almacenes involucrados', summaries.length], ['Productos con cantidades', new Set(rows.map(r => r.codigo)).size],
      ['Filas válidas', rows.length], ['Valor de apertura', importeInicial(sumarValoresIniciales(summaries.map(r => r.valor)))],
    ]} />
    {summaries.map(s => <details className="wizard-warehouse-group" key={s.almacen_codigo}>
      <summary><strong>{s.almacen_codigo} · {catalogos.almacenes.find(w => w.codigo === s.almacen_codigo)?.nombre ?? 'Almacén del catálogo validado'}</strong><span>{s.filas} filas · {importeInicial(s.valor)}</span></summary>
      <div><p className="wizard-help">{s.cantidades.map(c => `${c.cantidad} ${c.unidad}`).join(' · ')}. Cantidades separadas por unidad.</p>
        <TablaExistenciasIniciales rows={rows.filter(r => r.almacen_codigo === s.almacen_codigo)} caption={'Existencias de ' + s.almacen_codigo} /></div>
    </details>)}
    {errors.length > 0 && <div role="alert"><p className="wizard-callout">No se puede confirmar el inventario: corrige estas observaciones en una nueva versión del archivo. Se conserva el catálogo ya registrado.</p><ErroresIniciales rows={errors} /></div>}
    {!rows.length && !errors.length && <p className="wizard-callout">Este archivo no contiene cantidades iniciales. Puedes terminar con el catálogo registrado.</p>}
    <p className="wizard-help">La confirmación registra el archivo completo. No se seleccionan filas ni almacenes parcialmente.</p>
    {rows.length > 0 && <div className="wizard-opening-form">
      <ErpField label="Motivo de apertura" required hint="Explica el origen de las cantidades iniciales."><input value={motivo} minLength={3} maxLength={500} disabled={busy} onChange={e => onMotivo(e.target.value)} /></ErpField>
      {rows.some(r => Number(r.costo_unitario) === 0) && <label className="wizard-zero"><input type="checkbox" checked={cero} disabled={busy} onChange={e => onCero(e.target.checked)} />He revisado y acepto explícitamente los costos cero de este archivo.</label>}
    </div>}
    <p className="wizard-help">Omitir por ahora no registra inventario. Puedes recuperar este lote mientras su validación siga vigente (hasta {new Date(lote.vence_en).toLocaleString('es-PE')}). Si caduca, valida otra plantilla: los productos existentes se vinculan sin duplicarlos y la apertura exigirá nuevamente un almacén elegible y permiso.</p>
  </>;
}
