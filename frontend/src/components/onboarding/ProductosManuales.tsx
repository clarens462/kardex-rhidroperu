import { useEffect, useState } from 'react';
import type { CompraProducto } from '../../types/compra';
import type { ProductoManualInicial } from '../../api/configuracionIntegrada';
import { ErpField } from '../erp/ErpForm';
import { ErpDataTable } from '../erp/ErpDataTable';
import { UnidadCampo } from '../UnidadCampo';
const vacio: ProductoManualInicial = { codigo: null, descripcion: '', unidad: '', marca: null, cantidad_inicial: null, costo_unitario: null, fecha_apertura: null };
const unidadInicial = (unidades: string[]) => unidades.includes('UND') ? 'UND' : unidades[0] ?? '';
export function ProductosManuales({ unidades, busy, onRevisar, soloCatalogo = false, onDirtyChange, puedeCrearUnidad = false, onUnidadCreada }: {
  unidades: string[]; busy: boolean; onRevisar: (rows: ProductoManualInicial[]) => void; puedeCrearUnidad?: boolean; onUnidadCreada?: (unidad: string) => void;
  soloCatalogo?: boolean; productoInicial?: CompraProducto; onDirtyChange?: (dirty: boolean) => void;
}) {
  const [form, setForm] = useState<ProductoManualInicial>(() => ({ ...vacio, unidad: unidadInicial(unidades) }));
  const [formVersion, setFormVersion] = useState(0);
  const [auto, setAuto] = useState(true), [drafts, setDrafts] = useState<ProductoManualInicial[]>([]);
  const dirty = !!(form.codigo || form.descripcion || form.marca || drafts.length);
  useEffect(() => { onDirtyChange?.(dirty); }, [dirty, onDirtyChange]);
  function field(key: keyof ProductoManualInicial, value: string) { setForm(p => ({ ...p, [key]: key === 'descripcion' || key === 'unidad' ? value : value || null })); }
  return <div className="wizard-card"><h3>Nuevo producto</h3><p>Completa los datos del producto. Antes de confirmar, Kardex validara su codigo e identidad. Registrar productos no genera stock.</p>
    <form onSubmit={e => {
      e.preventDefault();
      const actual = { ...form, codigo: auto ? null : form.codigo };
      if ((e.nativeEvent as SubmitEvent).submitter?.dataset.otro === undefined) { onRevisar([...drafts, actual]); return; }
      setDrafts(p => [...p, actual]); setForm({ ...vacio, unidad: unidadInicial(unidades) }); setFormVersion(v => v + 1); setAuto(true);
    }}>
      <fieldset disabled={busy} className="almacenes-form"><label><input type="checkbox" checked={auto}  onChange={e => setAuto(e.target.checked)} />Generar código de producto automáticamente</label>
        {!auto && <ErpField label="Código de producto" required><input required  maxLength={50} value={form.codigo ?? ''} onChange={e => field('codigo', e.target.value)} /></ErpField>}
        <ErpField label="Descripción" required><input required  minLength={2} maxLength={300} value={form.descripcion} onChange={e => field('descripcion', e.target.value)} /></ErpField>
        <ErpField label="Marca"><input  maxLength={100} value={form.marca ?? ''} onChange={e => field('marca', e.target.value)} /></ErpField>
        <UnidadCampo key={formVersion} unidades={unidades} value={form.unidad} onChange={u => field('unidad', u)} puedeCrear={puedeCrearUnidad} onCreada={u => onUnidadCreada?.(u)} />
        {!soloCatalogo && <details><summary>Existencias iniciales opcionales</summary><p>Deja la cantidad vacía para registrar solo el catálogo.</p>
          <ErpField label="Cantidad inicial"><input inputMode="decimal" value={form.cantidad_inicial ?? ''} onChange={e => field('cantidad_inicial', e.target.value)} /></ErpField>
          <ErpField label="Costo unitario"><input inputMode="decimal" value={form.costo_unitario ?? ''} onChange={e => field('costo_unitario', e.target.value)} /></ErpField>
          <ErpField label="Fecha de apertura"><input type="date" value={form.fecha_apertura ?? ''} onChange={e => field('fecha_apertura', e.target.value)} /></ErpField></details>}
        <div className="wizard-result-actions"><button className="erp-button erp-button-primary" type="submit">{drafts.length ? `Revisar ${drafts.length + 1} productos` : 'Revisar producto'}</button><button className="erp-button" type="submit" data-otro="">Agregar otro</button></div>
      </fieldset></form>
    {drafts.length > 0 && <><ErpDataTable rows={drafts.map((r, i) => ({ ...r, index: i }))} rowKey={r => r.index} caption="Productos para revisar" columns={[{ key: 'codigo', label: 'Código', render: r => r.codigo || 'Se propondrá al validar' }, { key: 'descripcion', label: 'Descripción', render: r => r.descripcion }, { key: 'cantidad', label: 'Cantidad', render: r => r.cantidad_inicial || 'Sin existencias' }, { key: 'quitar', label: 'Acción', render: r => <button className="erp-button" disabled={busy} onClick={() => setDrafts(p => p.filter((_, i) => i !== r.index))}>Quitar</button> }]} />
      <button className="erp-button" disabled={busy} onClick={() => onRevisar(drafts)}>Revisar solo los agregados</button></>}
  </div>;
}
