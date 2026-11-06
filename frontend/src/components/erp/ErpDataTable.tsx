import { useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { IconAnterior, IconBuscar, IconSiguiente } from '../../ui/iconBank';
import { ErpState } from './ErpFeedback';

export interface ErpColumn<T> {
  key: string; label: ReactNode; render: (row: T) => ReactNode; className?: string;
  value?: (row: T) => string | number;
}

export function ErpPagination({ page, pages, total, disabled = false, onChange }: {
  page: number; pages: number; total: number; disabled?: boolean; onChange: (page: number) => void;
}) {
  return <div className="erp-pagination"><span role="status">{total} registros · Página {page} de {Math.max(1, pages)}</span><div>
    <button type="button" className="erp-button" disabled={disabled || page <= 1} onClick={() => onChange(page - 1)}><IconAnterior size={18} aria-hidden="true" />Anterior</button>
    <button type="button" className="erp-button" disabled={disabled || page >= Math.max(1, pages)} onClick={() => onChange(page + 1)}>Siguiente<IconSiguiente size={18} aria-hidden="true" /></button>
  </div></div>;
}

/** For complete catalogue responses only. Server-paginated screens retain server pagination. */
export function ErpDataTable<T>({ rows, columns, rowKey, caption, searchText, searchLabel = 'Buscar registros', emptyState, filterControls, searchFieldLabel, paginado = true, mobileSummary, mobileActionKey }: {
  rows: T[]; columns: ErpColumn<T>[]; rowKey: (row: T) => string | number; caption: string;
  searchText?: (row: T) => string; searchLabel?: string; emptyState?: ReactNode;
  /** Optional catalogue controls; existing consumers retain their original toolbar. */
  filterControls?: ReactNode; searchFieldLabel?: string;
  /** false: lista corta editada en pantalla, sin paginar. */
  paginado?: boolean;
  /** Compact mobile disclosure; desktop and all other tables keep their current layout. */
  mobileSummary?: (row: T) => ReactNode; mobileActionKey?: string;
}) {
  const hasMobileSummary = !!mobileSummary;
  const [mobile, setMobile] = useState(() => window.matchMedia('(max-width:768px)').matches);
  useEffect(() => {
    if (!hasMobileSummary) return;
    const query = window.matchMedia('(max-width:768px)');
    const changed = () => setMobile(query.matches);
    query.addEventListener('change', changed);
    return () => query.removeEventListener('change', changed);
  }, [hasMobileSummary]);
  const compact = hasMobileSummary && mobile;
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [sort, setSort] = useState<{ key: string; desc: boolean } | null>(null);
  const filtered = useMemo(() => {
    const result = searchText ? rows.filter(row => searchText(row).toLocaleLowerCase('es').includes(search.trim().toLocaleLowerCase('es'))) : [...rows];
    const column = columns.find(column => column.key === sort?.key);
    if (column?.value && sort) result.sort((a, b) => {
      const left = column.value!(a), right = column.value!(b);
      const comparison = typeof left === 'number' && typeof right === 'number' ? left - right : String(left).localeCompare(String(right), 'es', { numeric: true });
      return comparison * (sort.desc ? -1 : 1);
    });
    return result;
  }, [rows, columns, searchText, search, sort]);
  const pages = Math.max(1, Math.ceil(filtered.length / 25));
  const current = Math.min(page, pages);
  const searchControl = <label className="erp-search">
    <IconBuscar size={18} aria-hidden="true" /><input type="search" aria-label={searchLabel} placeholder={searchLabel} value={search}
      onChange={event => { setSearch(event.target.value); setPage(1); }} /></label>;
  return <section>
    {searchText && <div className="erp-filter-bar">{filterControls}
      {searchFieldLabel ? <div className="erp-search-field"><span>{searchFieldLabel}</span>{searchControl}</div> : searchControl}
      <button type="button" className="erp-button" disabled={!search} onClick={() => { setSearch(''); setPage(1); }}>Limpiar búsqueda</button>
    </div>}
    {filtered.length === 0 ? (search || !emptyState ? <ErpState kind="empty" title="Sin registros" description={search ? 'Prueba otra búsqueda o limpia el filtro.' : 'No hay registros disponibles para tu acceso.'} /> : emptyState) :
      <>{!compact && <div className="erp-table-scroll" role="region" aria-label={caption} tabIndex={0}>
        <table className="erp-table"><caption>{caption}</caption><thead><tr>{columns.map(column => <th key={column.key} scope="col" className={column.className}
          aria-sort={sort?.key === column.key ? sort.desc ? 'descending' : 'ascending' : column.value ? 'none' : undefined}>
          {column.value ? <button type="button" onClick={() => { setSort({ key: column.key, desc: sort?.key === column.key ? !sort.desc : false }); setPage(1); }}>
            {column.label}<span aria-hidden="true">{sort?.key === column.key ? sort.desc ? '↓' : '↑' : '↕'}</span></button> : column.label}
        </th>)}</tr></thead><tbody>{(paginado ? filtered.slice((current - 1) * 25, current * 25) : filtered).map(row => <tr key={rowKey(row)}>
          {columns.map(column => <td key={column.key} className={column.className} data-label={typeof column.label === 'string' ? column.label : undefined}>{column.render(row)}</td>)}
        </tr>)}</tbody></table>
      </div>}
      {compact && mobileSummary && <div className="erp-mobile-list" aria-label={caption}>
        {(paginado ? filtered.slice((current - 1) * 25, current * 25) : filtered).map(row => <article className="erp-mobile-row" key={rowKey(row)}>
          <div className="erp-mobile-summary">{mobileSummary(row)}</div>
          {columns.filter(column => column.key === mobileActionKey).map(column => <div className="erp-mobile-actions" key={column.key}><span>{column.label}</span><div>{column.render(row)}</div></div>)}
          <details><summary>Ver todos los datos</summary><dl>{columns.filter(column => column.key !== mobileActionKey).map(column => <div key={column.key}><dt>{column.label}</dt><dd>{column.render(row)}</dd></div>)}</dl></details>
        </article>)}
      </div>}</>}
    {paginado && <ErpPagination page={current} pages={pages} total={filtered.length} onChange={setPage} />}
  </section>;
}
