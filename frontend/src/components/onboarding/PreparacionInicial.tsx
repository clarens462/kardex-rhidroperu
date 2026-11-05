import { Link } from 'react-router-dom';
import type { CatalogosIniciales } from '../../api/onboardingProductos';
import { ErpField } from '../erp/ErpForm';
import { ErpStatusBadge } from '../erp/ErpFeedback';
import { IconAlmacen, IconProducto } from '../../ui/iconBank';

export function PreparacionInicial({ catalogos, unidad, busy, onUnidad, onAprobar }: {
  catalogos: CatalogosIniciales; unidad: string; busy: boolean;
  onUnidad: (value: string) => void; onAprobar: () => void;
}) {
  const almacenes = catalogos.almacenes;
  const renderAlmacen = (w: typeof almacenes[number]) => <li key={w.id}>
    <div><strong>{w.codigo}</strong><span>{w.nombre}</span></div>
    <div className="wizard-badges"><ErpStatusBadge tone="neutral">Activo</ErpStatusBadge>
      <ErpStatusBadge tone={w.apertura && w.disponible ? 'success' : 'neutral'}>{w.apertura && w.disponible ? 'Elegible para apertura' : w.apertura ? 'Apertura no disponible' : 'Sin permiso de apertura'}</ErpStatusBadge></div>
    {(!w.apertura || !w.disponible) && <details className="wizard-warehouse-help"><summary>¿Por qué no admite apertura?</summary><small>Este almacén puede utilizarse para consultar productos, pero actualmente no está habilitado para inventario de apertura.
      {w.apertura ? ' Su disponibilidad depende de su historial, inventario y tipo de almacén.' : ' Se necesita una autorización específica para registrar cantidades iniciales.'}</small></details>}
  </li>;
  return <div className="wizard-preparation">
    <article className="wizard-card"><header><IconAlmacen size={22} aria-hidden="true" /><h3>Almacenes</h3><strong className="wizard-card-count">{almacenes.length}</strong></header>
      <p>Almacenes activos disponibles en tu catálogo autorizado. El permiso de apertura se comprueba por separado.</p>
      <p className="wizard-help">{almacenes.filter(w => w.apertura).length} con permiso de apertura · {almacenes.filter(w => w.apertura && w.disponible).length} elegibles actualmente.</p>
      {almacenes.length ? <><ul className="wizard-warehouses">{almacenes.slice(0, 2).map(renderAlmacen)}</ul>
        {almacenes.length > 2 && <details><summary>Ver {almacenes.length - 2} almacenes más</summary><ul className="wizard-warehouses">{almacenes.slice(2).map(renderAlmacen)}</ul></details>}</>
        : <p>No hay almacenes activos. Puedes registrar productos y preparar sus cantidades después de configurar un almacén autorizado.</p>}
      <Link className="erp-button" aria-disabled={busy || undefined} to="/maestros/almacenes" onClick={e => { if (busy) e.preventDefault(); }}>Ver almacenes</Link>
    </article>
    <article className="wizard-card"><header><IconProducto size={22} aria-hidden="true" /><h3>Unidades de medida</h3></header>
      {catalogos.unidades.length ? <div className="wizard-units">{catalogos.unidades.map(u => <ErpStatusBadge key={u}>{u}</ErpStatusBadge>)}</div> : <p>Aún no hay unidades autorizadas para tu catálogo.</p>}
      <p>UND y PAR requieren cantidades enteras. Las demás unidades utilizan la precisión permitida por el sistema (hasta dos decimales).</p>
      {catalogos.gestionar_unidades && <form onSubmit={e => { e.preventDefault(); onAprobar(); }} className="wizard-unit-form">
        <ErpField label="Nueva unidad" hint="Solo se autoriza la unidad; no se convierten cantidades."><input value={unidad} required maxLength={30} disabled={busy} onChange={e => onUnidad(e.target.value)} /></ErpField>
        <button className="erp-button" disabled={busy || !unidad.trim()}>Aprobar unidad</button>
      </form>}
    </article>
  </div>;
}
