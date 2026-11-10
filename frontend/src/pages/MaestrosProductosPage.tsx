import { lazy, Suspense, useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { consultarProductosCompra, obtenerUnidadesCompra } from '../api/compras';
import { catalogosIniciales } from '../api/onboardingProductos';
import type { CatalogosIniciales } from '../api/onboardingProductos';
import { mensajeApi } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { useCapacidadesConfiguracion } from '../hooks/useCapacidadesConfiguracion';
import type { CompraProducto } from '../types/compra';
import type { EstadoAsistenteModal } from './ConfiguracionProductosPage';
import { ErpDataTable, ErpPagination } from '../components/erp/ErpDataTable';
import { ErpPageHeader, ErpState, ErpStatusBadge } from '../components/erp/ErpFeedback';
import { ErpSidePanel } from '../components/erp/ErpSidePanel';
import { ErpTaskDialog } from '../components/erp/ErpTaskDialog';
import './MaestrosProductosPage.css';
import { CatalogoUnidades } from './MaestrosUnidadesPage';
import { AdjuntosOperativos } from '../components/AdjuntosOperativos';
import { PesoBrutoProducto } from '../components/PesoBrutoProducto';
const Asistente = lazy(() => import('./ConfiguracionProductosPage').then(m => ({ default: m.AsistenteProductos })));
export function MaestrosProductosPage() {
  const { usuario } = useAuth();
  return <CatalogoProductos key={`${usuario?.id}:${usuario?.tenant_id}:${localStorage.getItem('kardex_access_token')}`} />;
}
function CatalogoProductos() {
  const [params, setParams] = useSearchParams(), caps = useCapacidadesConfiguracion();
  const [rows, setRows] = useState<CompraProducto[]>([]), [query, setQuery] = useState(''), [search, setSearch] = useState('');
  const [page, setPage] = useState(1), [total, setTotal] = useState(0), [units, setUnits] = useState<string[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const selected = rows.find(row => row.id === selectedId);
  const [unit, setUnit] = useState(''), [error, setError] = useState(''), [busy, setBusy] = useState(true), [revision, setRevision] = useState(0);
  const [catalogos, setCatalogos] = useState<CatalogosIniciales>(), [modalError, setModalError] = useState('');
  const [status, setStatus] = useState<EstadoAsistenteModal>({ busy: false, dirty: false });
  const onStatus = useCallback((next: EstadoAsistenteModal) => setStatus(next), []);
  const [unitsStatus, setUnitsStatus] = useState({ busy: false, dirty: false });
  const managingUnits = params.get('unidades') === '1' && !params.has('modal');
  const requested = params.get('modal'), mode = requested === 'manual' || requested === 'excel' ? requested : null;
  const warehouse = catalogos?.almacenes.find(w => w.id === Number(params.get('almacen')));
  const canCreate = caps?.['catalogos.productos.crear'] === true && caps?.['onboarding.ver'] === true, canImport = caps?.['onboarding.ver'] === true;
  useEffect(() => {
    let active = true; setBusy(true); setError(''); setRows([]);
    void consultarProductosCompra(search, page, unit).then(result => { if (active) { setRows(result.items); setTotal(result.total); } }).catch(e => { if (active) setError(mensajeApi(e)); }).finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [search, revision, page, unit]);
  useEffect(() => { let active = true; void obtenerUnidadesCompra().then(result => { if (active) setUnits(result); }).catch(() => { if (active) setUnits([]); }); return () => { active = false; }; }, [revision]);
  useEffect(() => {
    if (!mode) return; let active = true; setModalError('');
    void catalogosIniciales().then(result => { if (active) setCatalogos(result); }).catch(e => { if (active) setModalError(mensajeApi(e)); });
    return () => { active = false; };
  }, [mode]);
  useEffect(() => {
    if (!mode || warehouse || catalogos?.almacenes.length !== 1) return;
    setParams(actual => { const value = new URLSearchParams(actual); value.set('almacen', String(catalogos.almacenes[0].id)); return value; }, { replace: true });
  }, [mode, warehouse, catalogos, setParams]);
  function open(next: 'manual' | 'excel') {
    const value = new URLSearchParams(params); value.set('modal', next); value.delete('lote'); value.set('paso', '1');
    if (next === 'manual') value.set('modo', 'manual'); else value.delete('modo');
    setStatus({ busy: false, dirty: false }); setParams(value, { replace: true });
  }
  function close() {
    const value = new URLSearchParams(params); for (const key of ['modal', 'paso', 'modo', 'lote']) value.delete(key);
    setParams(value, { replace: true }); if (status.estado === 'PRODUCTOS' || status.estado === 'COMPLETADO') setRevision(r => r + 1);
  }
  const visible = rows;
  return <div className="erp-page maestro-productos">
    <ErpPageHeader title="Productos" module="MAESTROS" description="Catálogo único de tu empresa. Las existencias se consultan por almacén." actions={<div className="products-actions">
      <button className="erp-button" disabled={!canImport} onClick={() => { const value = new URLSearchParams(params); value.set('unidades', '1'); setParams(value, { replace: true }); }}>Gestionar unidades</button>
      <button className="erp-button" disabled={!canImport} onClick={() => open('excel')}>Importar Excel</button><button className="erp-button erp-button-primary" disabled={!canCreate} onClick={() => open('manual')}>+ Nuevo producto</button>
    </div>} />
    <div className={selected ? "products-workspace has-detail" : "products-workspace"}><section className="products-catalog" aria-label="Catálogo de productos">
      <form className="products-filters" onSubmit={e => { e.preventDefault(); setPage(1); if (search === query.trim()) setRevision(r => r + 1); else setSearch(query.trim()); }}>
        <label>Buscar por código, descripción o marca<input className="erp-input" type="search" maxLength={100} value={query} onChange={e => setQuery(e.target.value)} /></label>
        <label>Unidad de medida<select className="erp-input" value={unit} onChange={e => { setUnit(e.target.value); setPage(1); }} disabled={busy || !units.length}><option value="">Todas las unidades</option>{units.map(value => <option key={value}>{value}</option>)}</select></label>
        <button className="erp-button" disabled={busy}>Buscar</button><button className="erp-button" type="button" disabled={!query && !search && !unit} onClick={() => { setPage(1); setQuery(''); setSearch(''); setUnit(''); }}>Limpiar</button>
      </form>
      <div className="products-note"><ErpStatusBadge tone="success">Productos activos</ErpStatusBadge><span>Búsqueda y paginación en el catálogo de tu empresa.</span></div>
      {error ? <ErpState kind="error" title="No se pudo consultar el catálogo" description={error} onRetry={() => setRevision(r => r + 1)} /> : busy ? <ErpState kind="loading" title="Cargando catálogo autorizado…" /> : <ErpDataTable paginado={false} key={`${search}:${unit}:${revision}`} rows={visible} rowKey={p => p.id} caption="Catálogo de productos de tu empresa" columns={[
        { key: 'codigo', label: 'Código', value: p => p.codigo, render: p => p.codigo },
        { key: 'descripcion', label: 'Descripción', render: p => p.descripcion }, { key: 'marca', label: 'Marca', render: p => p.marca ?? '—' }, { key: 'unidad', label: 'Unidad', render: p => p.unidad },
        { key: 'estado', label: 'Estado', render: () => <ErpStatusBadge tone="success">Activo</ErpStatusBadge> },
        { key: 'detalle', label: 'Detalle', render: p => <button type="button" className="erp-button" aria-label={`Ver detalle de ${p.codigo}`} onClick={() => setSelectedId(p.id)}>Ver detalle</button> },
      ]} />}
      {!error && <ErpPagination page={page} pages={Math.ceil(total / 50)} total={total} disabled={busy} onChange={setPage} />}
    </section>
    {selected && <ErpSidePanel title={selected.codigo} onClose={() => setSelectedId(null)}>
      <dl><dt>Descripción</dt><dd>{selected.descripcion}</dd><dt>Marca</dt><dd>{selected.marca ?? '—'}</dd><dt>Unidad de medida</dt><dd>{selected.unidad}</dd><dt>Estado</dt><dd><ErpStatusBadge tone="success">Activo</ErpStatusBadge></dd></dl>
      <PesoBrutoProducto key={selected.id} productoId={selected.id} unidad={selected.unidad} puedeEditar={caps?.['catalogos.productos.crear'] === true} />
      <AdjuntosOperativos entidad="productos" id={selected.id} nombre={`${selected.codigo} · ${selected.descripcion}`} />
    </ErpSidePanel>}</div>
    {mode && <ErpTaskDialog title={mode === 'manual' ? 'Nuevo producto' : 'Importar Excel'} description="Reutiliza el registro M07. El catálogo es compartido; la APERTURA se confirma por separado." busy={status.busy} dirty={status.dirty} onClose={close} wide={mode === 'excel'}>
      {mode === 'manual' && !canCreate || mode === 'excel' && !canImport ? <ErpState kind="error" title="Sin acceso a esta operación" description="Solicita revisar los permisos de registro de productos." /> : modalError ? <ErpState kind="error" title="No se pudo preparar la operación" description={modalError} /> : !catalogos ? <ErpState kind="loading" title="Consultando almacenes autorizados…" /> : !warehouse ? <div className="products-warehouse"><label>Almacén de referencia<select className="erp-input" value="" onChange={e => { const value = new URLSearchParams(params); value.set('almacen', e.target.value); setParams(value, { replace: true }); }}><option value="">Selecciona un almacén autorizado</option>{catalogos.almacenes.map(w => <option key={w.id} value={w.id}>{w.codigo} · {w.nombre}</option>)}</select></label><p>Se usa el contexto del flujo M07. El alta no registra stock automáticamente.</p></div> : <Suspense fallback={<ErpState kind="loading" title="Preparando el formulario M07…" />}><Asistente enModal modoModal={mode} onStatus={onStatus} /></Suspense>}
    </ErpTaskDialog>}
    {managingUnits && <ErpTaskDialog title="Gestionar unidades" description="Catálogo compartido de unidades de medida de tu empresa." busy={unitsStatus.busy} dirty={unitsStatus.dirty} discardDescription="El código de unidad sin guardar se descartará." onClose={() => { const value = new URLSearchParams(params); value.delete('unidades'); setParams(value, { replace: true }); setUnitsStatus({ busy: false, dirty: false }); }}>
      {canImport ? <CatalogoUnidades onUpdated={setCatalogos} onStatus={setUnitsStatus} /> : <ErpState kind="error" title="Sin acceso al catálogo de unidades" />}
    </ErpTaskDialog>}
  </div>;
}
