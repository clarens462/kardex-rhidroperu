import { useEffect, useState } from 'react';
import { obtenerCatalogoProveedoresCompra } from '../api/compras';
import { mensajeApi } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { useCapacidadesConfiguracion } from '../hooks/useCapacidadesConfiguracion';
import { NuevoProveedorModal } from '../components/ComprasAltaRapida';
import { ErpDataTable } from '../components/erp/ErpDataTable';
import { ErpPageHeader, ErpState, ErpStatusBadge } from '../components/erp/ErpFeedback';
import type { CompraProveedor } from '../types/compra';
import './MaestrosCatalogPolish.css';
import { categoriasProveedor, ofertaProveedorTexto } from '../types/proveedorOferta';
import type { CategoriaProveedor } from '../types/proveedorOferta';
import '../components/ProveedorOferta.css';
import './MaestrosProveedoresPage.css';

export function MaestrosProveedoresPage() {
  const { usuario } = useAuth();
  return <CatalogoProveedores key={`${usuario?.id}:${usuario?.tenant_id}:${localStorage.getItem('kardex_access_token')}`} />;
}

function CatalogoProveedores() {
  const caps = useCapacidadesConfiguracion();
  const [rows, setRows] = useState<CompraProveedor[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [revision, setRevision] = useState(0);
  const [creating, setCreating] = useState(false);
  const [ofertaDisponible, setOfertaDisponible] = useState(false);
  const [categoria, setCategoria] = useState('');
  useEffect(() => {
    let active = true;
    void obtenerCatalogoProveedoresCompra().then(result => { if (active) { setRows(result.proveedores); setOfertaDisponible(result.ofertaDisponible); } })
      .catch(e => { if (active) setError(mensajeApi(e)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [revision]);
  function reload() {
    setRows([]); setError(''); setSuccess(''); setLoading(true); setRevision(value => value + 1);
  }
  return <div className="erp-page maestro-proveedores">
    <ErpPageHeader module="Maestros" title="Proveedores" description="Proveedores activos disponibles para las compras de tu empresa." actions={<div className="suppliers-actions">
      <button type="button" className="erp-button" disabled={loading || creating} onClick={reload}>Actualizar</button>
      {caps?.['catalogos.proveedores.crear'] === true && <button type="button" className="erp-button erp-button-primary" disabled={loading || !!error} onClick={() => { setSuccess(''); setCreating(true); }}>Nuevo proveedor</button>}
    </div>} />
    {success && <p role="status">{success}</p>}
    <section className="suppliers-catalog" aria-label="Catálogo de proveedores">
      {loading ? <ErpState kind="loading" title="Cargando proveedores…" /> : error ? <ErpState kind="error" title="No se pudo consultar el catálogo" description={error} onRetry={reload} /> : <ErpDataTable
        filterControls={<div className="supplier-category-filter"><label htmlFor="proveedores-categoria">Categoría de oferta<select id="proveedores-categoria" className="erp-input" value={categoria} disabled={loading || !ofertaDisponible} onChange={e=>setCategoria(e.target.value)}><option value="">Todas las categorías</option>{categoriasProveedor.map(([code,label])=><option key={code} value={code}>{label}</option>)}</select></label>{!ofertaDisponible&&<p>La clasificación de productos y servicios está pendiente de habilitación.</p>}</div>}
        searchFieldLabel="Buscar proveedor" emptyState={!rows.length?<div className="masters-empty"><ErpState kind="empty" title="Aún no hay proveedores" description={caps?.['catalogos.proveedores.crear'] ? 'Añade tu primer proveedor con Nuevo proveedor. Podrás seleccionarlo al registrar tus próximas compras.' : 'Aquí verás los proveedores activos de tu empresa cuando un usuario autorizado los registre.'} /><p className="masters-empty-hint">Razón social y RUC opcional en un solo registro.</p></div>:undefined} rows={rows.filter(row=>!categoria||row.categorias_oferta?.includes(categoria as CategoriaProveedor))} rowKey={row => row.id} caption="Proveedores activos de tu empresa" searchLabel="Buscar proveedor, categoría o suministro" searchText={row => `${row.razon_social} ${ofertaProveedorTexto(row)}`} columns={[
        { key: 'razon_social', label: 'Razón social', value: row => row.razon_social, render: row => row.razon_social },
        { key: 'oferta', label: 'Qué provee', render: row => <div className="supplier-offer-summary"><div className="supplier-category-chips">{categoriasProveedor.filter(([code])=>row.categorias_oferta?.includes(code)).map(([code,label,short])=><span key={code} title={label}><ErpStatusBadge>{short}</ErpStatusBadge></span>)}{!row.categorias_oferta?.length&&<span className="supplier-unclassified">Sin clasificar</span>}</div>{row.detalle_oferta&&<details className="supplier-supplies"><summary aria-label={`Ver suministros de ${row.razon_social}`}>Ver suministros</summary><p>{row.detalle_oferta}</p></details>}</div> },
        { key: 'estado', label: 'Estado', render: () => <ErpStatusBadge tone="success">Activo</ErpStatusBadge> },
      ]} />}
    </section>
    {caps?.['catalogos.proveedores.crear'] === true && <NuevoProveedorModal mostrarOferta ofertaDisponible={ofertaDisponible} abierto={creating} onCerrar={() => setCreating(false)} onCreado={row => {
      setRows(current => [...current.filter(item => item.id !== row.id), row].sort((a, b) => a.razon_social.localeCompare(b.razon_social, 'es')));
      setSuccess(`Proveedor ${row.razon_social} registrado correctamente.`);
    }} />}
  </div>;
}
