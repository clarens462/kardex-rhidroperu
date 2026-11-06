import { lazy, Suspense, useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useAuth } from '../../auth/AuthContext';
import { consultarProductosCompra } from '../../api/compras';
import { mensajeApi } from '../../api/client';
import type { CompraProducto } from '../../types/compra';
import type { CatalogosIniciales } from '../../api/onboardingProductos';
import type { EstadoAsistenteModal } from '../../pages/ConfiguracionProductosPage';
import { ErpTaskDialog } from '../erp/ErpTaskDialog';
import { ErpState, ErpStatusBadge } from '../erp/ErpFeedback';
import { ErpDataTable, ErpPagination } from '../erp/ErpDataTable';
import { guardarContextoModal } from './modalContext';

const Asistente = lazy(() => import('../../pages/ConfiguracionProductosPage').then(module => ({ default: module.AsistenteProductos })));
type Mode = 'manual' | 'excel' | 'catalogo';
type Warehouse = CatalogosIniciales['almacenes'][number];

function CatalogoConsulta() {
  const [query, setQuery] = useState(''), [rows, setRows] = useState<CompraProducto[]>(), [error, setError] = useState(''), [busy, setBusy] = useState(false);
  const [page, setPage] = useState(1), [total, setTotal] = useState(0), [searched, setSearched] = useState('');
  async function search(next = 1, term = query.trim()) {
    if (busy) return; setBusy(true); setError('');
    try { const result = await consultarProductosCompra(term, next); setRows(result.items); setTotal(result.total); setPage(next); setSearched(term); }
    catch (e) { setError(mensajeApi(e)); } finally { setBusy(false); }
  }
  return <div className="task-catalog"><p>Consulta y recorre las páginas del catálogo operativo de productos activos de tu empresa.</p>
    <form onSubmit={event => { event.preventDefault(); void search(); }}><label>Buscar por código, descripción o marca<input className="erp-input" maxLength={100} value={query} onChange={event => setQuery(event.target.value)} /></label><button className="erp-button erp-button-primary" disabled={busy}>{busy ? 'Buscando…' : 'Buscar'}</button></form>
    {error && <ErpState kind="error" title="No se pudo consultar el catálogo" description={error} />}
    {busy ? <ErpState kind="loading" title="Consultando productos…" /> : rows ? <ErpDataTable paginado={false} rows={rows} rowKey={p => p.id} caption="Catálogo autorizado · productos activos" columns={[
      { key: 'codigo', label: 'Código', render: p => p.codigo }, { key: 'descripcion', label: 'Descripción', render: p => p.descripcion },
      { key: 'marca', label: 'Marca', render: p => p.marca ?? '—' }, { key: 'unidad', label: 'Unidad', render: p => p.unidad },
      { key: 'estado', label: 'Estado', render: () => <ErpStatusBadge tone="success">Activo</ErpStatusBadge> },
    ]} /> : <ErpState kind="empty" title="Busca un producto" description="No se descarga el catálogo hasta que solicites la búsqueda." />}
    {rows && <ErpPagination page={page} pages={Math.ceil(total / 50)} total={total} disabled={busy} onChange={p => void search(p, searched)} />}
  </div>;
}

export function Etapa2Productos({ warehouse, canCreate, canCatalog, onChangeWarehouse, onCommitted }: {
  warehouse?: Warehouse; canCreate: boolean; canCatalog: boolean; onChangeWarehouse: () => void; onCommitted: () => void;
}) {
  const [params, setParams] = useSearchParams(), { usuario } = useAuth();
  const requested = params.get('modal'), mode = (['manual', 'excel', 'catalogo'].includes(requested ?? '') ? requested : null) as Mode | null;
  const [status, setStatus] = useState<EstadoAsistenteModal>({ busy: false, dirty: false });
  const onStatus = useCallback((next: EstadoAsistenteModal) => setStatus(next), []);
  const scope = `kardex-modal:${usuario?.tenant_id}:${usuario?.id}:${usuario?.rol}`;
  useEffect(() => { guardarContextoModal(scope, params); }, [scope, params]);
  function open(nextMode: Mode) {
    setStatus({ busy: false, dirty: false });
    const next = new URLSearchParams(params); next.set('modal', nextMode);
    if (warehouse) next.set('almacen', String(warehouse.id));
    if (nextMode === 'manual') { next.delete('lote'); next.set('paso', '1'); } else if (!next.has('lote')) next.set('paso', '1');
    if (nextMode === 'manual') next.set('modo', 'manual'); else if (nextMode === 'excel') next.delete('modo');
    setParams(next, { replace: true });
  }
  function close() { guardarContextoModal(scope, params); const next = new URLSearchParams(params); next.delete('modal'); setParams(next, { replace: true }); if (mode !== 'catalogo' && (status.estado === 'PRODUCTOS' || status.estado === 'COMPLETADO')) onCommitted(); }
  const title = mode === 'manual' ? 'Nuevo producto' : mode === 'excel' ? 'Importar Excel' : 'Consultar catálogo';
  return <section className="setup-section" aria-labelledby="setup-productos"><header><div><span className="setup-step">ETAPA 2</span><h2 id="setup-productos">Productos e inventario</h2></div></header>
    <p>Registra productos o importa Excel sin salir de esta pantalla. El catálogo pertenece a tu empresa; crear productos no genera stock. La APERTURA se confirma por separado.</p>
    {warehouse ? <p className="setup-selected"><strong>{warehouse.codigo} · {warehouse.nombre}</strong><br />{warehouse.apertura && warehouse.disponible ? 'Elegible para APERTURA inicial.' : warehouse.apertura ? 'Este almacén ya no admite APERTURA inicial.' : 'Tu cuenta no tiene permiso de APERTURA en este almacén.'}</p> : <p className="wizard-callout">Selecciona un almacén autorizado en la etapa 1 para registrar productos o importar Excel.</p>}
    <div className="wizard-result-actions"><button className="erp-button erp-button-primary" disabled={!warehouse || !canCreate} onClick={() => open('manual')}>Nuevo producto</button>
      <button className="erp-button erp-button-primary" disabled={!warehouse} onClick={() => open('excel')}>Importar Excel</button>
      <button className="erp-button" disabled={!canCatalog} onClick={() => open('catalogo')}>Consultar catálogo</button>
      {warehouse && <button className="erp-button" onClick={onChangeWarehouse}>Cambiar almacén</button>}
    </div>
    {warehouse && !canCreate && <p className="wizard-help">Tu cuenta necesita permiso de creación de productos para confirmar nuevos registros. Puedes consultar las operaciones autorizadas.</p>}
    {mode && <ErpTaskDialog title={title} wide={mode === 'excel'} description={warehouse ? `${warehouse.codigo} · ${warehouse.nombre}. ${warehouse.apertura && warehouse.disponible ? 'Elegible para APERTURA.' : 'APERTURA no disponible para esta selección.'}` : 'Catálogo de la empresa de tu sesión.'} busy={mode !== 'catalogo' && status.busy} dirty={mode !== 'catalogo' && status.dirty} onClose={close}>
      {mode === 'catalogo' ? canCatalog ? <CatalogoConsulta /> : <ErpState kind="error" title="Sin acceso al catálogo" description="Solicita al administrador revisar el permiso de consulta de productos." /> : warehouse ? <Suspense fallback={<ErpState kind="loading" title="Preparando la operación…" />}>
        <Asistente enModal modoModal={mode} onStatus={onStatus} />
      </Suspense> : <ErpState kind="error" title="Selecciona un almacén autorizado" description="Cierra esta ventana y selecciona un almacén de la etapa 1." />}
    </ErpTaskDialog>}
  </section>;
}
