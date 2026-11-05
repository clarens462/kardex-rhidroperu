import { useEffect, useId, useState } from 'react';
import { Eye } from 'lucide-react';
import { IconActualizar, IconBuscar, IconFiltrar } from '../../ui/iconBank';
import type { CompraHistorialFiltros, CompraHistorialItem, CompraHistorialListado } from '../../types/compra';
import { ErpPagination } from '../erp/ErpDataTable';
import { ErpField } from '../erp/ErpForm';
import { ErpState, ErpStatusBadge } from '../erp/ErpFeedback';
import { DetalleCompraHistorial } from './DetalleCompraHistorial';
import { dineroHistorial } from './historialFormato';
import './HistorialCompras.css';

interface Props {
  items: CompraHistorialItem[]; cargando: boolean; resumen: CompraHistorialListado | null;
  pagina: number; onPagina: (page: number) => void; error: string | null; onActualizar: () => void;
  filtros: CompraHistorialFiltros; onFiltros: (filtros: CompraHistorialFiltros) => void;
}
function EstadoCompra({ value }: { value: string }) {
  return <ErpStatusBadge tone={value === 'ANULADO' ? 'danger' : value === 'CONFIRMADO' ? 'success' : 'neutral'}>{value}</ErpStatusBadge>;
}
export function HistorialCompras({ items, cargando, resumen, pagina, onPagina, error, onActualizar, filtros, onFiltros }: Props) {
  const [texto, setTexto] = useState(filtros.buscar || '');
  const [expanded, setExpanded] = useState(false), [draft, setDraft] = useState(filtros);
  const [selected, setSelected] = useState<{ id: number; trigger: HTMLButtonElement } | null>(null);
  const filterId = useId();
  const fechasInvalidas = !!draft.fecha_desde && !!draft.fecha_hasta && draft.fecha_desde > draft.fecha_hasta;
  useEffect(() => {
    if (texto.trim() === (filtros.buscar || '')) return;
    const timer = window.setTimeout(() => onFiltros({ ...filtros, buscar: texto.trim() || undefined }), 350);
    return () => window.clearTimeout(timer);
  }, [texto, filtros, onFiltros]);
  const filtrado = Object.values(filtros).some(Boolean);
  return <section className="erp-card compras-history">
    <div className="erp-card-header"><div><h2 className="erp-card-title">Historial de compras</h2><p className="erp-card-description">Consulta las compras registradas de tu empresa.</p></div><button type="button" className="erp-button" disabled={cargando} onClick={onActualizar}><IconActualizar size={17} aria-hidden="true" />{cargando ? 'Actualizando…' : 'Actualizar'}</button></div>
    <div className="history-toolbar"><label className="history-search"><span>Buscar compra</span><div><IconBuscar size={18} aria-hidden="true" /><input type="search" maxLength={100} placeholder="ID, proveedor o documento" value={texto} onChange={e => setTexto(e.target.value)} /></div></label>
      <button type="button" className="erp-button" aria-expanded={expanded} aria-controls={filterId} onClick={() => setExpanded(value => !value)}><IconFiltrar size={17} aria-hidden="true" />Filtros</button>
      <button type="button" className="erp-button" disabled={!filtrado && !texto && !Object.values(draft).some(Boolean)} onClick={() => { setTexto(''); setDraft({}); onFiltros({}); }}>Limpiar filtros</button>
    </div>
    <form id={filterId} hidden={!expanded} className="history-filters" onSubmit={e => { e.preventDefault(); if (!fechasInvalidas) onFiltros({ ...draft, buscar: texto.trim() || undefined }); }}>
      <ErpField label="Fecha desde"><input type="date" value={draft.fecha_desde || ''} onChange={e => setDraft({ ...draft, fecha_desde: e.target.value || undefined })} /></ErpField>
      <ErpField label="Fecha hasta" error={fechasInvalidas ? 'Debe ser igual o posterior a la fecha desde.' : undefined}><input type="date" value={draft.fecha_hasta || ''} onChange={e => setDraft({ ...draft, fecha_hasta: e.target.value || undefined })} /></ErpField>
      <ErpField label="Proveedor"><select value={draft.proveedor_id || ''} onChange={e => setDraft({ ...draft, proveedor_id: e.target.value || undefined })}><option value="">Todos los proveedores</option>{resumen?.proveedores_disponibles?.map(p => <option key={p.id} value={p.id}>{p.razon_social}</option>)}</select></ErpField>
      <ErpField label="Estado"><select value={draft.estado || ''} onChange={e => setDraft({ ...draft, estado: e.target.value || undefined })}><option value="">Todos los estados</option>{resumen?.estados_disponibles?.map(estado => <option key={estado} value={estado}>{estado}</option>)}</select></ErpField>
      <button type="submit" className="erp-button" disabled={fechasInvalidas}>Aplicar filtros</button>
    </form>
    {error && <ErpState kind="error" title="No se pudo cargar el historial" description={error} onRetry={onActualizar} />}
    {cargando ? <ErpState kind="loading" title="Cargando historial…" /> : !error && items.length === 0 ? <ErpState kind="empty" title={filtrado ? 'Sin compras para estos filtros' : 'Sin compras registradas'} description={filtrado ? 'Prueba otra búsqueda o limpia los filtros.' : 'Las operaciones registradas aparecerán aquí.'} /> : !error && <div className="erp-table-scroll" role="region" aria-label="Historial de compras" tabIndex={0}>
      <table className="history-table history-list"><caption>Compras · Página {pagina} · Importes PEN</caption><thead><tr><th scope="col">Compra</th><th scope="col">Proveedor / documento</th><th scope="col">Productos</th><th scope="col">Estado</th><th scope="col" className="history-number">Total PEN</th><th scope="col">Acción</th></tr></thead><tbody>
        {items.map(compra => <tr key={compra.id}><td><strong>#{compra.id}</strong><span>{compra.fecha}</span></td><td><strong>{compra.proveedor ?? 'Sin proveedor registrado'}</strong><span>{compra.tipo_documento} {compra.numero_documento ?? 'Sin documento registrado'}</span></td><td className="history-number">{compra.total_productos}</td><td><EstadoCompra value={compra.estado} /></td><td className="history-number history-total">{dineroHistorial(compra.costo_total)}</td><td><button type="button" className="erp-button" aria-label={`Ver detalle de compra #${compra.id}`} onClick={e => setSelected({ id: compra.id, trigger: e.currentTarget })}><Eye size={17} aria-hidden="true" />Ver detalle</button></td></tr>)}
      </tbody></table>
    </div>}
    <ErpPagination page={pagina} pages={resumen?.total_paginas ?? 1} total={resumen?.total ?? 0} disabled={cargando} onChange={onPagina} />
    {selected && <DetalleCompraHistorial id={selected.id} trigger={selected.trigger} onClose={() => setSelected(null)} />}
  </section>;
}
