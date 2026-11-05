import { useEffect, useMemo, useState } from 'react';
import { catalogoUbigeo } from '../api/ubigeo';
import type { CatalogoUbigeo } from '../api/ubigeo';
import { mensajeApi } from '../api/client';
import './UbigeoSelector.css';

/** Linked department → province → district selectors. The ubigeo is derived, never typed. */
export function UbigeoSelector({ value, onChange, disabled }: { value: string | null; onChange: (ubigeo: string | null) => void; disabled?: boolean }) {
  const [catalogo, setCatalogo] = useState<CatalogoUbigeo>(), [error, setError] = useState('');
  // While a district is chosen, department/province derive from it; partial selections live in local state.
  const [depSel, setDep] = useState(''), [provSel, setProv] = useState('');
  const dep = value ? value.slice(0, 2) : depSel, prov = value ? value.slice(0, 4) : provSel;
  useEffect(() => { let active = true; void catalogoUbigeo().then(c => { if (active) setCatalogo(c); }).catch(e => { if (active) setError(mensajeApi(e)); }); return () => { active = false; }; }, []);
  const departamento = useMemo(() => catalogo?.departamentos.find(d => d.codigo === dep), [catalogo, dep]);
  const provincia = useMemo(() => departamento?.provincias.find(p => p.codigo === prov), [departamento, prov]);
  if (error) return <p role="alert">No se pudo cargar el catálogo de ubicaciones: {error}</p>;
  return <div className="ubigeo-selector">
    <label>Departamento<select aria-label="Departamento" disabled={disabled || !catalogo} value={dep} onChange={e => { setDep(e.target.value); setProv(''); onChange(null); }}>
      <option value="">{catalogo ? 'Selecciona…' : 'Cargando…'}</option>{catalogo?.departamentos.map(d => <option key={d.codigo} value={d.codigo}>{d.nombre}</option>)}</select></label>
    <label>Provincia<select aria-label="Provincia" disabled={disabled || !departamento} value={prov} onChange={e => { setDep(dep); setProv(e.target.value); onChange(null); }}>
      <option value="">Selecciona…</option>{departamento?.provincias.map(p => <option key={p.codigo} value={p.codigo}>{p.nombre}</option>)}</select></label>
    <label>Distrito<select aria-label="Distrito" disabled={disabled || !provincia} value={value ?? ''} onChange={e => onChange(e.target.value || null)}>
      <option value="">Selecciona…</option>{provincia?.distritos.map(d => <option key={d.ubigeo} value={d.ubigeo}>{d.nombre}</option>)}</select></label>
    <p className="ubigeo-codigo" aria-live="polite">Ubigeo: <strong>{value ?? '—'}</strong></p>
  </div>;
}
