import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { catalogosIniciales } from '../../api/onboardingProductos';
import type { CatalogosIniciales } from '../../api/onboardingProductos';
import { mensajeApi } from '../../api/client';
import { ErpPageHeader, ErpState, ErpStatusBadge } from '../erp/ErpFeedback';

export function AlmacenesIniciales({ almacenes, selected, onSelect }: {
  almacenes: CatalogosIniciales['almacenes']; selected?: number; onSelect?: (id: number) => void;
}) {
  const [query, setQuery] = useState(''), [page, setPage] = useState(0);
  const filtered = almacenes.filter(w => `${w.codigo} ${w.nombre}`.toLocaleLowerCase('es').includes(query.trim().toLocaleLowerCase('es')));
  const pages = Math.max(1, Math.ceil(filtered.length / 6)), current = Math.min(page, pages - 1);
  return <div className="setup-warehouses">
    <label className="setup-search">Buscar almacén<input className="erp-input" type="search" value={query} onChange={e => { setQuery(e.target.value); setPage(0); }} /></label>
    {!filtered.length && <ErpState kind="empty" title="No hay almacenes disponibles" description={query ? 'Prueba otro código o nombre.' : 'Crea un almacén o solicita acceso a uno existente para registrar productos.'} />}
    <div className="setup-warehouse-grid">{filtered.slice(current * 6, current * 6 + 6).map(w => <article key={w.id} className="setup-warehouse" data-selected={w.id === selected}>
      <header><span>{w.codigo}</span><h3>{w.nombre}</h3></header>
      <ErpStatusBadge tone={w.apertura && w.disponible ? 'success' : 'neutral'}>{w.apertura && w.disponible ? 'Elegible para APERTURA' : w.apertura ? 'No admite APERTURA inicial' : 'Sin permiso de APERTURA'}</ErpStatusBadge>
      <p>{w.apertura && w.disponible ? 'Confirma primero los productos y después las existencias iniciales.' : 'Puedes preparar productos sin cantidades. La apertura requiere permiso y un almacén elegible.'}</p>
      {onSelect ? <button className={`erp-button ${w.id === selected ? 'erp-button-primary' : ''}`} aria-pressed={w.id === selected} onClick={() => onSelect(w.id)}>{w.id === selected ? 'Almacén seleccionado' : 'Seleccionar almacén'}</button> : <div className="wizard-result-actions">
        <Link className="erp-button" to={`/configuracion-inicial/productos?almacen=${w.id}&modo=manual`}>Registro manual</Link>
        <Link className="erp-button" to={`/configuracion-inicial/productos?almacen=${w.id}&paso=2`}>Cargar Excel</Link>
      </div>}
    </article>)}</div>
    <nav className="setup-pagination" aria-label="Páginas de almacenes"><span>{filtered.length} almacenes · Página {current + 1} de {pages}</span><button className="erp-button" disabled={!current} onClick={() => setPage(current - 1)}>Anterior</button><button className="erp-button" disabled={current + 1 >= pages} onClick={() => setPage(current + 1)}>Siguiente</button></nav>
  </div>;
}

export function SeleccionAlmacenProductos() {
  const [catalogos, setCatalogos] = useState<CatalogosIniciales>(), [error, setError] = useState(''), [version, setVersion] = useState(0);
  useEffect(() => { let active = true; setError(''); void catalogosIniciales().then(c => { if (active) setCatalogos(c); }).catch(e => { if (active) setError(mensajeApi(e)); }); return () => { active = false; }; }, [version]);
  return <div className="erp-page onboarding-productos">
    <ErpPageHeader title="Productos e inventario" module="Configuración inicial" description="Selecciona el almacén para registrar productos manualmente o importar Excel. El catálogo se comparte en tu empresa; las existencias corresponden a cada almacén." actions={<Link className="erp-button" to="/configuracion-inicial">Configurar mi empresa</Link>} />
    {error ? <ErpState kind="error" title="No se pudo consultar tu acceso" description={error} onRetry={() => setVersion(v => v + 1)} /> : !catalogos ? <ErpState kind="loading" title="Consultando almacenes autorizados…" /> : <section className="setup-section"><h2>Elige dónde registrar los productos</h2><AlmacenesIniciales almacenes={catalogos.almacenes} /></section>}
  </div>;
}
