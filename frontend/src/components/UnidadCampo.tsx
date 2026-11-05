import { useId, useState } from 'react';
import { aprobarUnidadInicial } from '../api/onboardingProductos';
import { mensajeApi } from '../api/client';
import { ErpField } from './erp/ErpForm';

// Solo sugerencias de texto: una unidad no existe hasta que el servidor la aprueba, y nunca se convierten cantidades.
const HABITUALES = ['UND', 'KG', 'M', 'M2', 'M3', 'L', 'GLN', 'CAJA', 'BOLSA', 'ROLLO', 'PAR'];
/** Misma normalización que aprobar_unidad(): "  kg " y "KG" son la misma unidad. */
export const normalizarUnidad = (texto: string) => texto.trim().replace(/\s+/g, ' ').toUpperCase();

export function UnidadCampo({ unidades: base, value, onChange, puedeCrear, onCreada, label = 'Unidad' }: {
  unidades: string[]; value: string; onChange: (unidad: string) => void; puedeCrear: boolean; onCreada?: (unidad: string) => void; label?: string;
}) {
  const [creadas, setCreadas] = useState<string[]>([]);
  const unidades = [...new Set([...base, ...creadas])];
  const lista = useId();
  const [texto, setTexto] = useState(value), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const codigo = normalizarUnidad(texto), pendiente = !!codigo && !unidades.includes(codigo);
  const sugeridas = puedeCrear ? [...new Set([...unidades, ...HABITUALES])] : unidades;
  function escribir(valor: string) {
    setTexto(valor); setError('');
    const normal = normalizarUnidad(valor);
    onChange(unidades.includes(normal) ? normal : '');
  }
  async function crear() {
    setBusy(true); setError('');
    try { await aprobarUnidadInicial(codigo); setCreadas(actual => [...actual, codigo]); onCreada?.(codigo); onChange(codigo); setTexto(codigo); }
    catch (e) { setError(mensajeApi(e)); }
    finally { setBusy(false); }
  }
  return <div className="unidad-campo">
    <ErpField label={label} required hint={pendiente && !puedeCrear ? 'Esa unidad no existe. Elige una de la lista o pide que la autoricen.' : 'Escribe para buscar.'}>
      <input required list={lista} maxLength={30} autoComplete="off" value={texto} aria-invalid={pendiente} ref={el => el?.setCustomValidity(pendiente ? 'Elige una unidad de la lista o créala.' : '')} onChange={e => escribir(e.target.value)} />
    </ErpField>
    <datalist id={lista}>{sugeridas.map(u => <option key={u} value={u} />)}</datalist>
    {pendiente && puedeCrear && <button type="button" className="erp-button" disabled={busy} onClick={() => void crear()}>{busy ? 'Creando…' : `Crear unidad ${codigo}`}</button>}
    {error && <p role="alert">{error}</p>}
  </div>;
}
