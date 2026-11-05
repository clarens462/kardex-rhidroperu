import { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { invalidarLecturasSesion } from '../api/lecturasSesion';
import { capacidadesAlmacenes, estadoAlmacen, guardarAlmacen, listarAlmacenes, ROLES_OPERATIVOS } from '../api/almacenes';
import type { Almacen, AlmacenDatos, CapacidadesAlmacenes } from '../api/almacenes';
import { mensajeApi } from '../api/client';
import { ErpDataTable } from '../components/erp/ErpDataTable';
import type { ErpColumn } from '../components/erp/ErpDataTable';
import { ErpField, ErpFormActions, ErpFormSection } from '../components/erp/ErpForm';
import { ErpPageHeader, ErpState, ErpStatusBadge } from '../components/erp/ErpFeedback';
import { useErpConfirmation } from '../components/erp/useErpConfirmation';
import { UbigeoSelector } from '../components/UbigeoSelector';
import { textoUbicacion } from '../api/ubigeo';
import './MaestrosAlmacenesPage.css';

const vacio: AlmacenDatos = { codigo: '', nombre: '', activo: true, direccion: '', ubigeo: null, codigo_establecimiento_sunat: '' };
export function MaestrosAlmacenesPage({ integrado = false }: { integrado?: boolean }) {
  const [params, setParams] = useSearchParams();
  const [lista, setLista] = useState<Almacen[]>([]), [caps, setCaps] = useState<CapacidadesAlmacenes>();
  const [form, setForm] = useState<AlmacenDatos | null>(null), [original, setOriginal] = useState<Almacen>();
  const [buscar, setBuscar] = useState(''), [estado, setEstado] = useState('activos');
  const [loading, setLoading] = useState(true), [busy, setBusy] = useState(false), [version, setVersion] = useState(0);
  const [error, setError] = useState(''), [aviso, setAviso] = useState('');
  const lock = useRef(false), { request, dialog } = useErpConfirmation();
  useEffect(() => {
    let active = true;
    void capacidadesAlmacenes().then(async access => {
      if (active) setCaps(access);
      if (!access.ver) { if (active) setError('No tienes permiso para consultar almacenes.'); return; }
      const rows = await listarAlmacenes();
      if (active) setLista(rows);
    }).catch(e => { if (active) setError(mensajeApi(e)); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [version]);
  useEffect(() => {
    if (params.get('nuevo') !== '1' || !caps?.crear || loading) return;
    setForm({ ...vacio, generar_codigo: true }); setOriginal(undefined);
    setParams(previous => { const next = new URLSearchParams(previous); next.delete('nuevo'); return next; }, { replace: true });
  }, [params, caps?.crear, loading, setParams]);
  async function save(row?: Almacen) {
    if (lock.current || loading || (!row && !form)) return;
    lock.current = true; setBusy(true); setError(''); setAviso('');
    try {
      if (row && !await request({ title: row.activo ? 'Inactivar almacén' : 'Activar almacén',
        confirmLabel: row.activo ? 'Inactivar' : 'Activar', destructive: row.activo,
        body: <><p>{row.codigo} · {row.nombre}</p><p>Se comprobarán las referencias operativas antes de inactivar. El inventario y el historial se conservan.</p></> })) return;
      const result = row ? await estadoAlmacen(row) : await guardarAlmacen(form!, original);
      setLista(prev => [...prev.filter(p => p.id !== result.id), result].sort((a, b) => a.codigo.localeCompare(b.codigo)));
      setForm(null); setOriginal(undefined); setAviso(`Almacén guardado correctamente. ${result.nombre} · Código: ${result.codigo}`);
    } catch (e) { setError(mensajeApi(e)); } finally { lock.current = false; setBusy(false); }
  }
  const columns: ErpColumn<Almacen>[] = [
    { key: 'codigo', label: 'Código', value: p => p.codigo, render: p => <strong>{p.codigo}</strong> },
    { key: 'nombre', label: 'Almacén', value: p => p.nombre, render: p => p.nombre },
    { key: 'ubicacion', label: 'Ubicación', value: p => textoUbicacion(p.ubicacion), render: p => p.ubicacion ? <span title={p.direccion ?? ''}>{p.direccion}<br /><small>{textoUbicacion(p.ubicacion)}</small></span> : <small>Sin ubicación registrada</small> },
    { key: 'estado', label: 'Estado', value: p => Number(p.activo), render: p => <ErpStatusBadge tone={p.activo ? 'success' : 'neutral'}>{p.activo ? 'ACTIVO' : 'INACTIVO'}</ErpStatusBadge> },
    { key: 'acciones', label: 'Acciones', render: p => <div className="almacenes-acciones">
      {p.editar && <button className="erp-button" disabled={busy || loading} onClick={() => { setOriginal(p); setForm({ rol_operativo: p.rol_operativo ?? null, codigo: p.codigo, nombre: p.nombre, activo: p.activo, direccion: p.direccion ?? '', ubigeo: p.ubigeo, codigo_establecimiento_sunat: p.codigo_establecimiento_sunat ?? '' }); setError(''); }}>Editar</button>}
      {p.cambiar_estado && <button className="erp-button" disabled={busy || loading} onClick={() => void save(p)}>{p.activo ? 'Inactivar' : 'Activar'}</button>}
    </div> },
  ];
  const rows = lista.filter(p => (estado === 'todos' || p.activo === (estado === 'activos')) && `${p.codigo} ${p.nombre}`.toLocaleLowerCase('es').includes(buscar.trim().toLocaleLowerCase('es')));
  return <div className="erp-page almacenes-page">
    <ErpPageHeader level={integrado ? 2 : 1} title={integrado ? 'Paso 1: Configura tus almacenes' : 'Almacenes'} module={integrado ? 'Configuración inicial' : 'Maestros'} description="Configura los almacenes de tu organización." actions={caps?.crear && <button className="erp-button erp-button-primary" disabled={busy || loading} onClick={() => { setOriginal(undefined); setForm({ ...vacio, generar_codigo: true }); setError(''); }}>Nuevo almacén</button>} />
    {dialog}
    {loading && !caps?.ver && <ErpState kind="loading" title="Comprobando acceso a almacenes…" />}
    {error && <ErpState kind="error" title="Revisa la operación" description={error} />}{aviso && <p role="status">{aviso}</p>}
    {caps?.ver && <>
      <div className="almacenes-resumen" aria-label="Resumen de almacenes">{[['Total de almacenes', lista.length], ['Activos', lista.filter(p => p.activo).length], ['Inactivos', lista.filter(p => !p.activo).length]].map(([label, value]) => <div key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
      <div className="erp-filter-bar almacenes-filtros">
        <label>Buscar por código o nombre<input className="erp-input" type="search" value={buscar} onChange={e => setBuscar(e.target.value)} /></label>
        <label>Estado<select className="erp-select" value={estado} onChange={e => setEstado(e.target.value)}><option value="activos">Activos</option><option value="inactivos">Inactivos</option><option value="todos">Todos</option></select></label>
        <button className="erp-button" onClick={() => { setBuscar(''); setEstado('activos'); }}>Limpiar filtros</button>
        <button className="erp-button" disabled={busy || loading} onClick={() => { invalidarLecturasSesion(); setLoading(true); setError(''); setForm(null); setVersion(v => v + 1); }}>Actualizar</button>
      </div>
      {form && <form onSubmit={e => { e.preventDefault(); void save(); }}><ErpFormSection title={original ? 'Editar almacén' : 'Nuevo almacén'}><fieldset disabled={busy || loading} className="almacenes-form">
        {!original && <label><input type="checkbox" checked={!!form.generar_codigo} onChange={e => setForm({ ...form, generar_codigo: e.target.checked, codigo: '' })} />Generar código automáticamente</label>}
        {!form.generar_codigo && <ErpField label="Código identificador" required><input required maxLength={20} pattern="[A-Za-z0-9][A-Za-z0-9_-]*" value={form.codigo} onChange={e => setForm({ ...form, codigo: e.target.value })} /></ErpField>}
        <ErpField label="Nombre" required><input required minLength={2} maxLength={150} value={form.nombre} onChange={e => setForm({ ...form, nombre: e.target.value })} /></ErpField>
        <ErpField label="Función del almacén" hint="Indica qué operaciones usan este almacén. Cada función admite un solo almacén activo."><select className="erp-select" value={form.rol_operativo ?? ''} onChange={e => setForm({ ...form, rol_operativo: (e.target.value || null) as AlmacenDatos['rol_operativo'] })}><option value="">Sin función</option>{Object.entries(ROLES_OPERATIVOS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></ErpField>
        <ErpField label="Dirección física" hint="Opcional. Se reutiliza en entregas y guías de remisión."><input maxLength={250} value={form.direccion} onChange={e => setForm({ ...form, direccion: e.target.value })} /></ErpField>
        <UbigeoSelector value={form.ubigeo} onChange={ubigeo => setForm({ ...form, ubigeo })} />
        {(form.direccion.trim() !== '') !== (form.ubigeo !== null) && <p role="status" className="almacenes-aviso">Completa la dirección y el distrito, o deja ambos vacíos.</p>}
        <ErpField label="Código de establecimiento SUNAT" hint="Solo si este almacén es un establecimiento declarado en tu RUC (4 dígitos; 0000 es el domicilio fiscal)."><input inputMode="numeric" maxLength={4} pattern="[0-9]{4}" value={form.codigo_establecimiento_sunat} onChange={e => setForm({ ...form, codigo_establecimiento_sunat: e.target.value.replace(/\D/g, '') })} /></ErpField>
        {!original && <ErpField label="Estado inicial"><select value={String(form.activo)} onChange={e => setForm({ ...form, activo: e.target.value === 'true' })}><option value="true">Activo</option><option value="false">Inactivo</option></select></ErpField>}
        <ErpFormActions><button type="submit" className="erp-button erp-button-primary">{busy ? 'Guardando…' : 'Guardar almacén'}</button><button type="button" className="erp-button" onClick={() => setForm(null)}>Cancelar</button></ErpFormActions>
      </fieldset></ErpFormSection></form>}
      {loading ? <ErpState kind="loading" title="Cargando almacenes…" /> : <ErpDataTable rows={rows} columns={columns} rowKey={p => p.id} caption="Almacenes de tu organización" />}
    </>}
  </div>;
}
