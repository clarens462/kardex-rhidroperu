import { useEffect, useState } from 'react';
import { guardarConductor, guardarVehiculo, transporteGre } from '../api/gre';
import type { Conductor, Vehiculo } from '../api/gre';
import { mensajeApi } from '../api/client';
import { ErpDataTable } from '../components/erp/ErpDataTable';
import type { ErpColumn } from '../components/erp/ErpDataTable';
import { ErpField, ErpFormActions, ErpFormSection } from '../components/erp/ErpForm';
import { ErpPageHeader, ErpState, ErpStatusBadge } from '../components/erp/ErpFeedback';
import { useCapacidadesGre } from '../hooks/useCapacidadesGre';
import './MaestrosAlmacenesPage.css';

type FormConductor = Omit<Conductor, 'id'> & { id?: number };
type FormVehiculo = { id?: number; placa: string; descripcion: string; conductor_habitual_id: string; activo: boolean };
const DOCS: [string, string][] = [['1', 'DNI'], ['4', 'Carnet de extranjería'], ['7', 'Pasaporte'], ['A', 'Cédula diplomática']];
const conductorVacio: FormConductor = { tipo_documento: '1', numero_documento: '', nombres: '', apellidos: '', licencia: '', activo: true };
const nombre = (c?: Conductor) => c ? `${c.nombres} ${c.apellidos}` : '';

/** Reusable transport masters for the delivery guide (private transport). */
export function MaestrosTransportePage() {
  const caps = useCapacidadesGre();
  const puedeGestionar = !!caps?.['transporte.gestionar'];
  const [vehiculos, setVehiculos] = useState<Vehiculo[]>([]), [conductores, setConductores] = useState<Conductor[]>([]);
  const [fv, setFv] = useState<FormVehiculo | null>(null), [fc, setFc] = useState<FormConductor | null>(null);
  const [loading, setLoading] = useState(true), [busy, setBusy] = useState(false), [error, setError] = useState(''), [aviso, setAviso] = useState('');
  useEffect(() => {
    let active = true;
    void transporteGre().then(t => { if (active) { setVehiculos(t.vehiculos); setConductores(t.conductores); } })
      .catch(e => { if (active) setError(mensajeApi(e)); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  async function run(action: () => Promise<void>, ok: string) {
    setBusy(true); setError(''); setAviso('');
    try { await action(); setAviso(ok); } catch (e) { setError(mensajeApi(e)); } finally { setBusy(false); }
  }
  const saveVehiculo = () => run(async () => {
    const { id, ...d } = fv!;
    const r = await guardarVehiculo({ placa: d.placa, descripcion: d.descripcion.trim() || null, conductor_habitual_id: d.conductor_habitual_id ? Number(d.conductor_habitual_id) : null, activo: d.activo }, id);
    setVehiculos(prev => [...prev.filter(v => v.id !== r.id), r].sort((a, b) => a.placa.localeCompare(b.placa))); setFv(null);
  }, 'Vehículo guardado.');
  const saveConductor = () => run(async () => {
    const { id, ...d } = fc!;
    const r = await guardarConductor(d, id);
    setConductores(prev => [...prev.filter(c => c.id !== r.id), r].sort((a, b) => a.apellidos.localeCompare(b.apellidos))); setFc(null);
  }, 'Conductor guardado.');
  const colV: ErpColumn<Vehiculo>[] = [
    { key: 'placa', label: 'Placa', value: v => v.placa, render: v => <strong>{v.placa}</strong> },
    { key: 'descripcion', label: 'Descripción', value: v => v.descripcion ?? '', render: v => v.descripcion ?? '—' },
    { key: 'conductor', label: 'Conductor habitual', value: v => nombre(conductores.find(c => c.id === v.conductor_habitual_id)), render: v => nombre(conductores.find(c => c.id === v.conductor_habitual_id)) || '—' },
    { key: 'estado', label: 'Estado', value: v => Number(v.activo), render: v => <ErpStatusBadge tone={v.activo ? 'success' : 'neutral'}>{v.activo ? 'ACTIVO' : 'INACTIVO'}</ErpStatusBadge> },
    { key: 'acciones', label: 'Acciones', render: v => puedeGestionar && <button className="erp-button" disabled={busy} onClick={() => setFv({ id: v.id, placa: v.placa, descripcion: v.descripcion ?? '', conductor_habitual_id: v.conductor_habitual_id ? String(v.conductor_habitual_id) : '', activo: v.activo })}>Editar</button> },
  ];
  const colC: ErpColumn<Conductor>[] = [
    { key: 'nombre', label: 'Conductor', value: c => nombre(c), render: c => <strong>{nombre(c)}</strong> },
    { key: 'doc', label: 'Documento', value: c => c.numero_documento, render: c => `${DOCS.find(d => d[0] === c.tipo_documento)?.[1]} ${c.numero_documento}` },
    { key: 'licencia', label: 'Licencia', value: c => c.licencia, render: c => c.licencia },
    { key: 'estado', label: 'Estado', value: c => Number(c.activo), render: c => <ErpStatusBadge tone={c.activo ? 'success' : 'neutral'}>{c.activo ? 'ACTIVO' : 'INACTIVO'}</ErpStatusBadge> },
    { key: 'acciones', label: 'Acciones', render: c => puedeGestionar && <button className="erp-button" disabled={busy} onClick={() => setFc({ ...c })}>Editar</button> },
  ];
  return <div className="erp-page almacenes-page">
    <ErpPageHeader title="Transporte" module="Maestros" description="Vehículos y conductores para las guías de remisión con transporte privado."
      actions={puedeGestionar && <><button className="erp-button erp-button-primary" disabled={busy} onClick={() => { setFv({ placa: '', descripcion: '', conductor_habitual_id: '', activo: true }); setFc(null); }}>Nuevo vehículo</button>
        <button className="erp-button" disabled={busy} onClick={() => { setFc({ ...conductorVacio }); setFv(null); }}>Nuevo conductor</button></>} />
    {error && <ErpState kind="error" title="Revisa la operación" description={error} />}{aviso && <p role="status">{aviso}</p>}
    {fv && <form onSubmit={e => { e.preventDefault(); void saveVehiculo(); }}><ErpFormSection title={fv.id ? 'Editar vehículo' : 'Nuevo vehículo'}><fieldset disabled={busy} className="almacenes-form">
      <ErpField label="Placa" required hint="Letras y números, sin guiones."><input required minLength={5} maxLength={8} value={fv.placa} onChange={e => setFv({ ...fv, placa: e.target.value.toUpperCase() })} /></ErpField>
      <ErpField label="Descripción"><input maxLength={150} value={fv.descripcion} onChange={e => setFv({ ...fv, descripcion: e.target.value })} /></ErpField>
      <ErpField label="Conductor habitual"><select value={fv.conductor_habitual_id} onChange={e => setFv({ ...fv, conductor_habitual_id: e.target.value })}><option value="">Sin conductor habitual</option>{conductores.filter(c => c.activo).map(c => <option key={c.id} value={c.id}>{nombre(c)} · Lic. {c.licencia}</option>)}</select></ErpField>
      <ErpField label="Estado"><select value={String(fv.activo)} onChange={e => setFv({ ...fv, activo: e.target.value === 'true' })}><option value="true">Activo</option><option value="false">Inactivo</option></select></ErpField>
      <ErpFormActions><button type="submit" className="erp-button erp-button-primary">Guardar vehículo</button><button type="button" className="erp-button" onClick={() => setFv(null)}>Cancelar</button></ErpFormActions>
    </fieldset></ErpFormSection></form>}
    {fc && <form onSubmit={e => { e.preventDefault(); void saveConductor(); }}><ErpFormSection title={fc.id ? 'Editar conductor' : 'Nuevo conductor'}><fieldset disabled={busy} className="almacenes-form">
      <ErpField label="Tipo de documento" required><select value={fc.tipo_documento} onChange={e => setFc({ ...fc, tipo_documento: e.target.value })}>{DOCS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></ErpField>
      <ErpField label="Número de documento" required><input required maxLength={15} value={fc.numero_documento} onChange={e => setFc({ ...fc, numero_documento: e.target.value.trim() })} /></ErpField>
      <ErpField label="Nombres" required><input required maxLength={150} value={fc.nombres} onChange={e => setFc({ ...fc, nombres: e.target.value })} /></ErpField>
      <ErpField label="Apellidos" required><input required maxLength={150} value={fc.apellidos} onChange={e => setFc({ ...fc, apellidos: e.target.value })} /></ErpField>
      <ErpField label="Licencia de conducir" required><input required minLength={5} maxLength={20} value={fc.licencia} onChange={e => setFc({ ...fc, licencia: e.target.value.toUpperCase() })} /></ErpField>
      <ErpField label="Estado"><select value={String(fc.activo)} onChange={e => setFc({ ...fc, activo: e.target.value === 'true' })}><option value="true">Activo</option><option value="false">Inactivo</option></select></ErpField>
      <ErpFormActions><button type="submit" className="erp-button erp-button-primary">Guardar conductor</button><button type="button" className="erp-button" onClick={() => setFc(null)}>Cancelar</button></ErpFormActions>
    </fieldset></ErpFormSection></form>}
    {loading ? <ErpState kind="loading" title="Cargando transporte…" /> : <>
      <ErpDataTable rows={vehiculos} columns={colV} rowKey={v => v.id} caption="Vehículos" />
      <ErpDataTable rows={conductores} columns={colC} rowKey={c => c.id} caption="Conductores" />
    </>}
  </div>;
}
