import { lazy, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Link } from 'react-router-dom';
import { SeleccionAlmacenProductos } from '../components/onboarding/SeleccionAlmacenProductos';
import { ProductosManuales } from '../components/onboarding/ProductosManuales';
import { CatalogoUnidades } from './MaestrosUnidadesPage';
import { excelAlmacen, plantillaAlmacen, revisarProductosManuales } from '../api/configuracionIntegrada';
import { useAuth } from '../auth/AuthContext';
import { mensajeApi } from '../api/client';
import { aprobarUnidadInicial, catalogosIniciales, confirmarAperturaInicial, confirmarProductosIniciales, consultarLoteInicial, descargarPlantillaInicial, subirPlantillaInicial } from '../api/onboardingProductos';
import type { CatalogosIniciales, LoteInicial } from '../api/onboardingProductos';
import { ErpPageHeader, ErpState } from '../components/erp/ErpFeedback';
import { ErpFormSection } from '../components/erp/ErpForm';
import { useErpConfirmation } from '../components/erp/useErpConfirmation';
import { PreparacionInicial } from '../components/onboarding/PreparacionInicial';
import { RevisionInicial } from '../components/onboarding/RevisionInicial';
import type { TabInicial } from '../components/onboarding/RevisionInicial';
import { ResultadoInicial } from '../components/onboarding/ResultadoInicial';
import { errorArchivoInicial, loteMasReciente, pasoDisponible, pasoRestaurado, pasosIniciales, productosConfirmados } from '../components/onboarding/wizardModel';
import type { PasoInicial } from '../components/onboarding/wizardModel';
import type { CompraProducto } from '../types/compra';
import { IconConfirmar, IconAdvertencia } from '../ui/iconBank';
import './ConfiguracionProductosPage.css';
import './ConfiguracionEmpresaPage.css';

const PlantillaInicial = lazy(() => import('../components/onboarding/PlantillaInicial').then(module => ({ default: module.PlantillaInicial })));
const InventarioInicial = lazy(() => import('../components/onboarding/InventarioInicial').then(module => ({ default: module.InventarioInicial })));

function recordarLote(key: string, id?: string) {
  try { if (id) sessionStorage.setItem(key, id); else sessionStorage.removeItem(key); } catch { /* URL still preserves the receipt. */ }
}
function loteRecordado(key: string) {
  try { return sessionStorage.getItem(key); } catch { return null; }
}

export function ConfiguracionProductosPage() {
  const { usuario } = useAuth();
  const [params] = useSearchParams();
  const remembered = loteRecordado(`kardex-inicial:${usuario?.tenant_id}:${usuario?.id}`);
  return params.get('almacen') || params.get('lote') || remembered ? <AsistenteProductos /> : <SeleccionAlmacenProductos />;
}

export interface EstadoAsistenteModal { busy: boolean; dirty: boolean; lote?: string; estado?: LoteInicial['estado'] }
export function AsistenteProductos({ enModal = false, modoModal = 'excel', productoInicial, onStatus, onNew }: {
  enModal?: boolean; modoModal?: 'manual' | 'excel'; productoInicial?: CompraProducto; onStatus?: (state: EstadoAsistenteModal) => void; onNew?: () => void;
} = {}) {
  const { usuario } = useAuth();
  const [params, setParams] = useSearchParams();
  const storageKey = `kardex-inicial:${usuario?.tenant_id}:${usuario?.id}`;
  const id = params.get('lote') ?? (params.has('almacen') ? null : loteRecordado(storageKey));
  const [catalogos, setCatalogos] = useState<CatalogosIniciales | null>(null), [lote, setLote] = useState<LoteInicial | null>(null);
  const [paso, setPaso] = useState<PasoInicial>(1), [tab, setTab] = useState<TabInicial>('productos');
  const [file, setFile] = useState<File | null>(null), [unidad, setUnidad] = useState('');
  const [automaticos, setAutomaticos] = useState(false), [manual, setManual] = useState(params.get('modo') === 'manual');
  const [motivo, setMotivo] = useState(''), [cero, setCero] = useState(false);
  const [busy, setBusy] = useState(false), [loading, setLoading] = useState(true), [revision, setRevision] = useState(0);
  const [error, setError] = useState(''), [aviso, setAviso] = useState('');
  const [manualDirty, setManualDirty] = useState(false);
  const [unitsStatus, setUnitsStatus] = useState({ busy: false, dirty: false });
  const lock = useRef(false), mounted = useRef(true), accepted = useRef<LoteInicial | null>(null);
  const inflight = useRef<{ key: string; promise: Promise<[CatalogosIniciales, LoteInicial | null]> } | null>(null);
  const panel = useRef<HTMLDivElement>(null), errorRef = useRef<HTMLDivElement>(null), stepsRef = useRef<HTMLOListElement>(null);
  const { request, dialog, confirming } = useErpConfirmation(enModal);
  const contextoId = lote ? lote.contexto_almacen?.id : Number(params.get('almacen')) || undefined;
  const contexto = catalogos?.almacenes.find(w => w.id === contextoId) ?? lote?.contexto_almacen;
  useEffect(() => { onStatus?.({ busy: busy || unitsStatus.busy, dirty: unitsStatus.dirty || lote?.estado === 'VALIDADO' || (paso === 1 && manualDirty) || (paso <= 2 && !!file), lote: lote?.id, estado: lote?.estado }); }, [busy, unitsStatus, manualDirty, paso, file, lote?.id, lote?.estado, onStatus]);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  useEffect(() => {
    let active = true;
    const key = `${storageKey}:${id ?? ''}:${revision}`;
    if (inflight.current?.key !== key) {
      inflight.current = { key, promise: Promise.all([catalogosIniciales(), id ? accepted.current?.id === id && revision === 0 ? Promise.resolve(accepted.current) : consultarLoteInicial(id) : Promise.resolve(null)]) };
    }
    void inflight.current.promise.then(([cat, batch]) => {
      if (!active) return;
      const actual = loteMasReciente(batch, accepted.current);
      setCatalogos(cat); setLote(actual); setPaso(pasoRestaurado(actual, new URLSearchParams(window.location.search).get('paso'))); setLoading(false);
      if (actual) recordarLote(storageKey, actual.id);
    }).catch(e => { if (active) { setCatalogos(null); setLote(null); setError(mensajeApi(e, 'No se pudo acceder a configuración inicial.')); setLoading(false); } });
    return () => { active = false; };
  }, [id, storageKey, revision]);
  useEffect(() => { if (error) errorRef.current?.focus(); }, [error]);
  useEffect(() => {
    if (loading) return;
    panel.current?.focus({ preventScroll: enModal });
    if (enModal) panel.current?.closest('.erp-task-body')?.scrollTo({ top: 0 });
    const steps = stepsRef.current, current = steps?.querySelector('[aria-current=step]');
    if (steps && current) {
      const area = steps.getBoundingClientRect(), active = current.getBoundingClientRect();
      steps.scrollLeft += active.left - area.left - (area.width - active.width) / 2;
    }
  }, [paso, loading, confirming, enModal]);
  useEffect(() => {
    if (!busy) return;
    const leaving = (e: BeforeUnloadEvent) => { e.preventDefault(); };
    const followingLink = (e: MouseEvent) => { if (e.target instanceof Element && e.target.closest('a[href]:not([download])')) { e.preventDefault(); e.stopPropagation(); } };
    window.addEventListener('beforeunload', leaving); document.addEventListener('click', followingLink, true);
    return () => { window.removeEventListener('beforeunload', leaving); document.removeEventListener('click', followingLink, true); };
  }, [busy]);

  function ir(next: PasoInicial, batch = lote) {
    if (!pasoDisponible(next, batch)) return;
    setPaso(next);
    const search = new URLSearchParams(window.location.search);
    if (batch) search.set('lote', batch.id);
    search.set('paso', String(next)); setParams(search, { replace: true });
  }
  async function ejecutar(action: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true; setBusy(true); setError(''); setAviso('');
    try { await action(); } catch (e) { if (mounted.current) setError(mensajeApi(e, 'No se pudo completar la solicitud. Actualiza el lote para comprobar su estado antes de reintentar.')); }
    finally { lock.current = false; if (mounted.current) setBusy(false); }
  }
  function seleccionar(selected: File) {
    const invalid = errorArchivoInicial(selected);
    setError(invalid ?? ''); setFile(invalid ? null : selected);
  }
  async function validarArchivo() {
    if (!file) return;
    const invalid = errorArchivoInicial(file);
    if (invalid) { setError(invalid); return; }
    const batch = contextoId ? await excelAlmacen(contextoId, file, automaticos) : await subirPlantillaInicial(file);
    if (!mounted.current) return;
    accepted.current = batch; setLote(batch); setMotivo(''); setCero(false); setTab('productos');
    recordarLote(storageKey, batch.id); ir(3, batch); setAviso('Archivo validado. Revisa la información antes de guardar.');
  }
  async function aprobarUnidad() {
    if (!await request({ title: 'Aprobar unidad inicial', confirmLabel: 'Aprobar unidad', body: <p>Se autorizará la unidad <strong>{unidad.trim().toUpperCase()}</strong>. No se convertirán cantidades.</p> }) || !mounted.current) return;
    await aprobarUnidadInicial(unidad);
    const cat = await catalogosIniciales();
    if (mounted.current) { setCatalogos(cat); setUnidad(''); setAviso('Unidad autorizada. Ya puedes utilizarla en tu plantilla.'); }
  }
  async function confirmar(fase: 'productos' | 'apertura') {
    if (!lote) return;
    // El alta manual desde el catálogo ya pasó por el paso de revisión y no genera existencias: otra ventana no aporta.
    const ok = (fase === 'productos' && enModal && modoModal === 'manual') || await request({ title: fase === 'productos' ? 'Confirmar productos' : 'Confirmar inventario inicial',
      confirmLabel: fase === 'productos' ? 'Confirmar productos' : 'Registrar inventario inicial',
      body: <><p>{fase === 'productos' ? 'Se registrarán o vincularán los productos revisados. Esta operación no genera existencias.' : 'Se registrarán las cantidades y costos del archivo completo. Comprueba cada almacén antes de continuar.'}</p>
        <p>{lote.validacion?.productos.length ?? lote.productos.length} productos · {lote.validacion?.existencias.length ?? 0} filas de existencias.</p>
        {fase === 'apertura' && <p>El inventario confirmado conserva su historial y no admite anulación genérica.</p>}</> });
    if (!ok || !mounted.current) return;
    const batch = fase === 'productos' ? await confirmarProductosIniciales(lote) : await confirmarAperturaInicial(lote, motivo.trim(), cero);
    if (!mounted.current) return;
    accepted.current = batch; setLote(batch); ir(fase === 'productos' ? enModal && modoModal === 'manual' ? 5 : 4 : 5, batch);
    setAviso(fase === 'productos' ? 'Productos registrados. Las cantidades iniciales aún no están confirmadas.' : 'Inventario inicial registrado y comprobado.');
    if (fase === 'apertura') {
      try { const cat = await catalogosIniciales(); if (mounted.current) setCatalogos(cat); }
      catch { if (mounted.current) setAviso('Inventario confirmado. Actualiza para consultar la disponibilidad actual de los almacenes.'); }
    }
  }
  const confirmed = productosConfirmados(lote), validation = lote?.validacion;
  const errorsProducts = validation?.errores_productos.length ?? 0, errorsStock = validation?.errores_existencias.length ?? 0;
  const canConfirmProducts = lote?.estado === 'VALIDADO' && !!validation && !errorsProducts && !!catalogos?.crear_productos;
  const rows = validation?.existencias ?? [];
  const canOpen = lote?.estado === 'PRODUCTOS' && !!validation && rows.length > 0 && !errorsProducts && !errorsStock && motivo.trim().length >= 3 &&
    (!rows.some(r => Number(r.costo_unitario) === 0) || cero) && rows.every(r => catalogos?.almacenes.some(w => w.id === r.almacen_id && w.apertura && w.disponible));
  const titles = enModal ? [modoModal === 'manual' ? 'Datos del producto' : 'Descargar plantilla contextualizada', 'Seleccionar archivo Excel', 'Revisa la identidad y los datos', 'Confirmación independiente de existencias', 'Resultado de la operación'] : ['Antes de empezar', 'Descarga y completa tu plantilla', 'Revisa tu información antes de guardar', '¿Deseas registrar las existencias iniciales?', lote?.estado === 'COMPLETADO' ? 'Configuración inicial completada' : 'Productos registrados'];
  const steps: Array<{ label: string; n: PasoInicial }> = enModal ? modoModal === 'excel' ? [{ label: 'Plantilla', n: 1 }, { label: 'Archivo', n: 2 }, { label: 'Revisión', n: 3 }, { label: 'Confirmación', n: 4 }] : [{ label: 'Producto', n: 1 }, { label: 'Revisión', n: 3 }, { label: 'Resultado', n: 5 }] : pasosIniciales.map((label, index) => ({ label, n: index + 1 as PasoInicial }));
  if (enModal && lote && lote.contexto_almacen?.id !== Number(params.get('almacen'))) return <ErpState kind="error" title="El lote corresponde a otro contexto" description="Recupera este lote mediante su enlace original. No se utilizará con el almacén seleccionado." />;
  if (enModal && confirming) return <>{dialog}</>;
  if (!loading && catalogos && !lote && params.has('almacen') && !catalogos.almacenes.some(w => w.id === Number(params.get('almacen')))) {
    return <div className="erp-page onboarding-productos"><ErpPageHeader title="Productos e inventario" module="Configuración inicial" /><ErpState kind="error" title="Almacén no disponible" description="El almacén solicitado no está entre los autorizados por el servidor para tu sesión." /><Link className="erp-button" to="/configuracion-inicial/productos">Seleccionar un almacén autorizado</Link></div>;
  }
  return <div className="erp-page onboarding-productos">
    {!enModal && <ErpPageHeader title="Productos e inventario" module="Configuración inicial" description="Prepara tu catálogo y registra las cantidades iniciales cuando las necesites." />}
    {dialog}
    {error && <div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="Revisa la información" description={error} />
      {!catalogos && <button className="erp-button" onClick={() => { recordarLote(storageKey); accepted.current = null; const next = enModal ? new URLSearchParams(params) : new URLSearchParams(); next.delete('lote'); if (enModal) next.set('paso', '1'); setParams(next); setError(''); setLoading(true); setRevision(v => v + 1); }}>Volver a preparación</button>}</div>}
    {aviso && <p className="wizard-notice" role="status">{aviso}</p>}
    {loading ? <ErpState kind="loading" title="Comprobando configuración y permisos…" /> : catalogos && <>
      <nav aria-label="Pasos de configuración"><ol ref={stepsRef} className="wizard-steps" data-manual={enModal && modoModal === 'manual'}>{steps.map(({ label, n }, index) => {
        const available = pasoDisponible(n, lote);
        const completed = n === 1 ? paso > 1 || !!lote : n === 2 ? !!lote : n === 3 ? confirmed : n === 4 ? lote?.estado === 'COMPLETADO' : false;
        const correction = n === 3 && errorsProducts > 0 || n === 4 && errorsStock > 0;
        const status = n === paso ? 'Actual' : correction ? 'Requiere corrección' : completed ? 'Completado' : !available ? 'Bloqueado' : n === 4 && lote?.estado === 'PRODUCTOS' ? 'Opcional · sin confirmar' : 'Pendiente';
        const current = n === paso || enModal && n === 4 && paso === 5;
        return <li key={label} data-completed={completed} data-current={current}><button type="button" disabled={busy || !available} aria-current={current ? 'step' : undefined} onClick={() => ir(n)}>
          <span className="wizard-step-number">{correction ? <IconAdvertencia size={18} aria-hidden="true" /> : completed ? <IconConfirmar size={20} aria-hidden="true" /> : index + 1}</span><span>{label}<small>{status}</small></span>
        </button></li>;
      })}</ol></nav>
      <div ref={panel} tabIndex={-1} className="wizard-active-panel" data-step={paso} aria-label={`Paso ${paso}: ${titles[paso - 1]}`}>
        <div className="wizard-stage-label"><span>{enModal ? `Paso ${modoModal === 'manual' ? paso === 1 ? 1 : paso === 3 ? 2 : 3 : Math.min(paso, 4)} de ${steps.length}` : `Paso ${paso} de 5`}</span>{lote && <span>{lote.estado === 'VALIDADO' ? 'Archivo validado' : lote.estado === 'PRODUCTOS' ? 'Catálogo confirmado' : 'Inventario confirmado'}</span>}</div>
        <ErpFormSection title={titles[paso - 1]} description={!enModal && paso === 1 ? 'Verifica que tu empresa tenga almacenes y unidades de medida configurados.' : undefined}>
          {paso === 1 && enModal && modoModal === 'excel' ? <PlantillaInicial stage="plantilla" contexto={contexto?.codigo} automaticos={automaticos} onAutomaticos={setAutomaticos} file={file} busy={busy} onSelect={seleccionar} onDownload={() => void ejecutar(() => contextoId ? plantillaAlmacen(contextoId) : descargarPlantillaInicial())} /> : paso === 1 && (contextoId ? <>
            {!enModal && <p className="wizard-callout">Almacén: {contexto?.codigo ?? 'No disponible'} · {contexto?.nombre ?? 'Comprueba el acceso a este almacén.'}. Los productos se comparten dentro de tu empresa; las cantidades corresponden a este almacén.</p>}
            {!enModal && <div className="wizard-result-actions"><button className="erp-button" disabled={busy} onClick={() => setManual(true)}>Registrar productos manualmente</button><button className="erp-button" disabled={busy} onClick={() => ir(2)}>Importar productos desde Excel</button><Link className="erp-button" to="/configuracion-inicial">Cambiar de almacén</Link></div>}
            {(manual || enModal && modoModal === 'manual') && <ProductosManuales unidades={catalogos.unidades} busy={busy} soloCatalogo={enModal} productoInicial={productoInicial} onDirtyChange={setManualDirty} puedeCrearUnidad={catalogos.gestionar_unidades} onUnidadCreada={u => setCatalogos(c => c && { ...c, unidades: [...new Set([...c.unidades, u])].sort() })} onRevisar={rows => void ejecutar(async () => { const batch = await revisarProductosManuales(contextoId, rows, rows.some(r => !r.codigo)); accepted.current = batch; setLote(batch); recordarLote(storageKey, batch.id); ir(3, batch); })} />}
            {!enModal && <details><summary>Gestionar unidades</summary><CatalogoUnidades onUpdated={setCatalogos} onStatus={setUnitsStatus} /></details>}
          </> : <PreparacionInicial catalogos={catalogos} unidad={unidad} busy={busy} onUnidad={setUnidad} onAprobar={() => void ejecutar(aprobarUnidad)} />)}
          {paso === 2 && <PlantillaInicial stage={enModal ? 'archivo' : undefined} contexto={contexto?.codigo} automaticos={automaticos} onAutomaticos={setAutomaticos} file={file} busy={busy} onSelect={seleccionar} onDownload={() => void ejecutar(() => contextoId ? plantillaAlmacen(contextoId) : descargarPlantillaInicial())} />}
          {paso === 3 && lote && <RevisionInicial lote={lote} tab={tab} onTab={next => { if (!busy) setTab(next); }} />}
          {paso === 4 && lote && <InventarioInicial lote={lote} catalogos={catalogos} motivo={motivo} cero={cero} busy={busy} onMotivo={setMotivo} onCero={setCero} />}
          {paso === 5 && lote && <ResultadoInicial lote={lote} />}
          <footer className="wizard-actions">
            <div>{paso > 1 && <button className="erp-button" disabled={busy} onClick={() => ir(enModal && modoModal === 'manual' ? paso === 3 ? 1 : 3 : paso - 1 as PasoInicial)}>{paso === 3 ? enModal && modoModal === 'manual' ? 'Volver al producto' : 'Volver a Plantilla Excel' : 'Volver'}</button>}
              {paso === 2 && lote && <button className="erp-button" disabled={busy} onClick={() => ir(3)}>Ver revisión actual</button>}</div>
            <div>{paso === 1 && !(enModal && modoModal === 'manual') && <button className="erp-button erp-button-primary" disabled={busy} onClick={() => ir(2)}>{enModal ? 'Seleccionar archivo' : 'Continuar con plantilla'}</button>}
              {paso === 2 && <button className="erp-button erp-button-primary" disabled={busy || !file} onClick={() => void ejecutar(validarArchivo)}>Validar archivo</button>}
              {paso === 3 && (confirmed ? <button className="erp-button erp-button-primary" disabled={busy} onClick={() => ir(enModal && modoModal === 'manual' ? 5 : 4)}>Continuar</button> : <button className="erp-button erp-button-primary" disabled={busy || !canConfirmProducts} onClick={() => void ejecutar(() => confirmar('productos'))}>Confirmar productos</button>)}
              {paso === 4 && (lote?.estado === 'COMPLETADO' ? <button className="erp-button erp-button-primary" disabled={busy} onClick={() => ir(5)}>Ver resultado</button> : <><button className="erp-button" disabled={busy} onClick={() => ir(5)}>Omitir por ahora</button><button className="erp-button erp-button-primary" disabled={busy || !canOpen} onClick={() => void ejecutar(() => confirmar('apertura'))}>Confirmar inventario inicial</button></>)}
            </div>
          </footer>
          {enModal && paso === 5 && <button className="erp-button" disabled={busy} onClick={() => { onNew?.(); accepted.current = null; setLote(null); setFile(null); setManualDirty(false); setError(''); setAviso(''); recordarLote(storageKey); const next = new URLSearchParams(params); next.delete('lote'); next.set('paso', '1'); setParams(next, { replace: true }); }}>Nuevo registro</button>}
        </ErpFormSection>
      </div>
      {lote && <details className="wizard-receipt"><summary>Información de la validación</summary><p>Lote {lote.id}. {lote.estado === 'COMPLETADO' ? 'Inventario confirmado por el servidor.' : `Disponible hasta ${new Date(lote.vence_en).toLocaleString('es-PE')}.`}</p>
        <button className="erp-button" disabled={busy} onClick={() => { accepted.current = null; setLoading(true); setError(''); setRevision(v => v + 1); }}>Actualizar lote</button></details>}
    </>}
    {busy && <p role="status" className="wizard-processing">Procesando… espera el resultado antes de cambiar de pantalla.</p>}
  </div>;
}
