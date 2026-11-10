import { useEffect, useState } from 'react';
import { mensajeApi } from '../api/client';
import { guardarPesoProducto, obtenerPesoProducto } from '../api/maestrosGre';
import type { PesoProducto } from '../api/maestrosGre';
import { ErpField } from './erp/ErpForm';

const UNIDADES = { KGM: 'kg', TNE: 't' } as const;

/** UAT-005: peso bruto de UNA unidad de stock, para que la GRE calcule el peso total. Vacío = desconocido: la GRE pide el peso declarado. */
export function PesoBrutoProducto({ productoId, unidad, puedeEditar }: { productoId: number; unidad: string; puedeEditar: boolean }) {
  const [dato, setDato] = useState<PesoProducto | null>(null), [editando, setEditando] = useState(false);
  const [peso, setPeso] = useState(''), [unidadPeso, setUnidadPeso] = useState<'KGM' | 'TNE'>('KGM');
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [aviso, setAviso] = useState('');
  useEffect(() => {
    let activo = true;  // el detalle remonta este componente por producto (key), así que el estado ya empieza limpio
    void obtenerPesoProducto(productoId).then(d => { if (activo) setDato(d); }).catch(e => { if (activo) setError(mensajeApi(e)); });
    return () => { activo = false; };
  }, [productoId]);
  async function guardar(valor: string | null, u: 'KGM' | 'TNE' | null) {
    setBusy(true); setError(''); setAviso('');
    try { const d = await guardarPesoProducto(productoId, valor, u); setDato(d); setEditando(false); setAviso(valor ? 'Peso bruto guardado. Las GRE ya emitidas no cambian.' : 'Peso bruto quitado: la GRE pedirá el peso declarado.'); }
    catch (e) { setError(mensajeApi(e)); } finally { setBusy(false); }
  }
  const actual = dato?.peso_bruto_unitario ? `${dato.peso_bruto_unitario} ${UNIDADES[dato.unidad_peso_bruto ?? 'KGM']} por ${unidad}` : 'Sin registrar: la GRE pedirá el peso declarado y su confirmación.';
  return <section className="peso-producto" aria-labelledby={`peso-${productoId}`}>
    <h3 id={`peso-${productoId}`}>Peso bruto para la GRE</h3>
    {error && <p className="msg me" role="alert">{error}</p>}
    {aviso && <p className="msg mo" role="status">{aviso}</p>}
    {!editando ? <>
      <p>{dato ? actual : 'Consultando…'}</p>
      {puedeEditar && dato && <button type="button" className="erp-button" onClick={() => { setPeso(dato.peso_bruto_unitario ?? ''); setUnidadPeso(dato.unidad_peso_bruto ?? 'KGM'); setEditando(true); }}>{dato.peso_bruto_unitario ? 'Cambiar peso bruto' : 'Registrar peso bruto'}</button>}
    </> : <form className="peso-producto-form" onSubmit={e => { e.preventDefault(); void guardar(peso.trim(), unidadPeso); }}>
      <ErpField label={`Peso bruto de 1 ${unidad} (con embalaje)`} required hint="Dato verificado del producto. No se calcula desde el nombre ni desde la unidad.">
        <input required inputMode="decimal" pattern="[0-9]+([.][0-9]{1,6})?" value={peso} onChange={e => setPeso(e.target.value.trim())} /></ErpField>
      <ErpField label="Unidad del peso" required><select className="erp-select" value={unidadPeso} onChange={e => setUnidadPeso(e.target.value as 'KGM' | 'TNE')}><option value="KGM">Kilogramos</option><option value="TNE">Toneladas</option></select></ErpField>
      <div className="peso-producto-acciones"><button className="erp-button erp-button-primary" disabled={busy}>Guardar</button>
        {dato?.peso_bruto_unitario && <button type="button" className="erp-button" disabled={busy} onClick={() => void guardar(null, null)}>Quitar peso</button>}
        <button type="button" className="erp-button" disabled={busy} onClick={() => setEditando(false)}>Cancelar</button></div>
    </form>}
  </section>;
}
