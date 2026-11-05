import { useEffect, useRef, useState } from 'react';
import { aprobarUnidadInicial, catalogosIniciales } from '../api/onboardingProductos';
import type { CatalogosIniciales } from '../api/onboardingProductos';
import { invalidarLecturasSesion } from '../api/lecturasSesion';
import { mensajeApi } from '../api/client';
import { ErpDataTable } from '../components/erp/ErpDataTable';
import { ErpField, ErpFormActions, ErpFormSection } from '../components/erp/ErpForm';
import { ErpState } from '../components/erp/ErpFeedback';
import { Navigate } from 'react-router-dom';
import './MaestrosUnidadesPage.css';

export function MaestrosUnidadesPage() {
  return <Navigate to={{ pathname: '/maestros/productos', search: '?unidades=1' }} replace />;
}

export function CatalogoUnidades({ onUpdated, onStatus }: {
  onUpdated?: (catalog: CatalogosIniciales) => void;
  onStatus?: (state: { busy: boolean; dirty: boolean }) => void;
}) {
  const [catalog, setCatalog] = useState<CatalogosIniciales>();
  const [loading, setLoading] = useState(true), [error, setError] = useState('');
  const [revision, setRevision] = useState(0), [open, setOpen] = useState(false);
  const [code, setCode] = useState(''), [formError, setFormError] = useState('');
  const [busy, setBusy] = useState(false), [notice, setNotice] = useState('');
  const lock = useRef(false), mounted = useRef(true), errorRef = useRef<HTMLDivElement>(null);
  useEffect(() => { onStatus?.({ busy, dirty: open && !!code.trim() }); }, [busy, open, code, onStatus]);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  useEffect(() => {
    let active = true;
    void catalogosIniciales().then(value => { if (active) setCatalog(value); })
      .catch(e => { if (active) { setCatalog(undefined); setError(mensajeApi(e)); } })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [revision]);
  useEffect(() => { if (formError) errorRef.current?.focus(); }, [formError]);
  function reload() {
    invalidarLecturasSesion(); setLoading(true); setError(''); setNotice(''); setRevision(value => value + 1);
  }
  async function save() {
    if (lock.current || !catalog?.gestionar_unidades) return;
    const normalized = code.trim().replace(/\s+/g, ' ').toUpperCase();
    if (!normalized || normalized.length > 30 || Array.from(normalized).some(c => c.charCodeAt(0) < 32)) {
      setFormError('Ingresa una unidad de 1 a 30 caracteres.'); return;
    }
    if (catalog.unidades.includes(normalized)) {
      setNotice(`La unidad ${normalized} ya está disponible.`); setOpen(false); setCode(''); setFormError(''); return;
    }
    lock.current = true; setBusy(true); setFormError(''); setNotice('');
    try {
      await aprobarUnidadInicial(normalized);
      invalidarLecturasSesion();
      const next = await catalogosIniciales();
      if (!mounted.current) return;
      setCatalog(next);
      onUpdated?.(next);
      if (!next.unidades.includes(normalized)) {
        setFormError('La unidad no aparece disponible. Solicita revisar su estado antes de reintentar.'); return;
      }
      setOpen(false); setCode(''); setNotice(`Unidad ${normalized} registrada correctamente.`);
    } catch (e) { if (mounted.current) setFormError(mensajeApi(e)); }
    finally { lock.current = false; if (mounted.current) setBusy(false); }
  }
  return <div className="erp-page maestro-unidades" aria-busy={busy}>
    <div className="units-actions">
      <button type="button" className="erp-button" disabled={loading || busy} onClick={reload}>Actualizar</button>
      {catalog?.gestionar_unidades && !error && <button type="button" className="erp-button erp-button-primary" disabled={loading || busy || open} onClick={() => { setOpen(true); setFormError(''); setNotice(''); }}>Registrar unidad</button>}
    </div>
    {notice && <p role="status" className="units-notice">{notice}</p>}
    {open && catalog?.gestionar_unidades && !error && <ErpFormSection title="Registrar unidad" description="Usa el código con el que tu empresa mide sus materiales.">
      <form className="units-form" onSubmit={e => { e.preventDefault(); void save(); }}>
        <ErpField label="Código de unidad" required hint="Hasta 30 caracteres; se guarda en mayúsculas. Ejemplos: UND, KG o M."><input autoFocus required maxLength={30} value={code} disabled={busy} onChange={e => setCode(e.target.value)} /></ErpField>
        {formError && <div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="Revisa la unidad" description={formError} /></div>}
        <ErpFormActions><button type="submit" className="erp-button erp-button-primary" disabled={busy}>{busy ? 'Guardando…' : 'Guardar unidad'}</button><button type="button" className="erp-button" disabled={busy} onClick={() => { setOpen(false); setCode(''); setFormError(''); }}>Cancelar</button></ErpFormActions>
      </form>
    </ErpFormSection>}
    <section className="units-catalog" aria-label="Catálogo de unidades de medida">
      {loading ? <ErpState kind="loading" title="Cargando unidades…" /> : error ? <ErpState kind="error" title="No se pudo consultar el catálogo" description={error} onRetry={reload} /> : <ErpDataTable rows={(catalog?.unidades ?? []).map(codigo => ({ codigo }))} rowKey={row => row.codigo} caption="Unidades disponibles de tu empresa" searchLabel="Buscar unidad" searchText={row => row.codigo}
        emptyState={<ErpState kind="empty" title="Aún no hay unidades disponibles" description={catalog?.gestionar_unidades ? 'Registra una unidad para utilizarla al preparar productos.' : 'Un usuario autorizado debe preparar las unidades de tu empresa.'} />}
        columns={[{ key: 'codigo', label: 'Unidad', value: row => row.codigo, render: row => row.codigo }]} />}
    </section>
  </div>;
}
