import { useCallback, useEffect, useRef, useState } from 'react';
import { useAuth } from '../../auth/AuthContext';
import { mensajeApi } from '../../api/client';
import { obtenerCatalogosRequerimiento, obtenerRequerimientos } from '../../api/requerimientos';
import { obtenerCotizacion, obtenerCotizacionesRequerimiento } from '../../api/cotizaciones';
import { aceptacionInternaDisponible, obtenerCompradorasCotizacion, crearOrdenCompra, crearVersionOrden, ejecutarAccionOrden, obtenerPdfOrden, obtenerOrdenCompra, obtenerOrdenesCompraCotizacion } from '../../api/ordenesCompra';
import { esUnidadEntera, formatearCantidad } from '../../utils/cantidades';
import type { EmpresaCompradoraOpcion, OrdenCompraAccion } from '../../api/ordenesCompra';
import type { Cotizacion, CotizacionCompleta } from '../../types/cotizacion';
import type { OrdenCompra } from '../../types/ordenCompra';
import { ErpDataTable } from '../erp/ErpDataTable';
import { ErpField, ErpFormSection } from '../erp/ErpForm';
import { ErpConfirmationDialog, ErpPageHeader, ErpState, ErpStatusBadge } from '../erp/ErpFeedback';
import { ErpPrivateFilePreview } from '../erp/ErpPrivateFilePreview';
import type { DocumentoPrivado } from '../erp/ErpPrivateFilePreview';
import { PagosOrden } from './PagosOrden';
import './OrdenesCompra.css';

interface Props { cotizaciones: Pick<Cotizacion, 'id' | 'numero' | 'proveedor'>[]; onIrA?: (seccion: string) => void }
function dinero(valor: string | number, moneda: string) {
  const cantidad = Number(valor);
  if (!Number.isFinite(cantidad)) return 'Importe no disponible';
  try { return new Intl.NumberFormat('es-PE', { style: 'currency', currency: moneda }).format(cantidad); }
  catch { return `${moneda} ${cantidad.toFixed(2)}`; }
}
function fechaLocal() { return new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10); }
const etiquetas: Record<OrdenCompraAccion, string> = { 'enviar-aprobacion': 'Enviar a aprobación', aprobar: 'Aprobar orden', 'enviar-proveedor': 'Enviar al proveedor', 'registrar-aceptacion': 'Registrar aceptación del proveedor' };

async function cargarPorGrupos<T, R>(items: T[], consultar: (item: T) => Promise<R>): Promise<R[]> {
  const resultados: R[] = [];
  for (let i = 0; i < items.length; i += 10) resultados.push(...await Promise.all(items.slice(i, i + 10).map(consultar)));
  return resultados;
}

export function OrdenesCompra({ cotizaciones: proporcionadas, onIrA }: Props) {
  const { usuario } = useAuth();
  const [requerimientos, setRequerimientos] = useState(0);
  const [aprobadas, setAprobadas] = useState<Cotizacion[]>([]);
  const [cotizacionId, setCotizacionId] = useState(proporcionadas.length === 1 ? String(proporcionadas[0].id) : '');
  const [eligiendo, setEligiendo] = useState(false);
  const [sinAreas, setSinAreas] = useState(false);
  const [estadoFiltro, setEstadoFiltro] = useState('');
  const [verHistoricas, setVerHistoricas] = useState(false);
  const [ordenes, setOrdenes] = useState<OrdenCompra[]>([]);
  const [detalle, setDetalle] = useState<OrdenCompra | null>(null);
  const [revision, setRevision] = useState<CotizacionCompleta | null>(null);
  const [versionBase, setVersionBase] = useState<OrdenCompra | null>(null);
  const [cantidades, setCantidades] = useState<Record<number, string>>({});
  const [precios, setPrecios] = useState<Record<number, string>>({});
  const [comentarioVersion, setComentarioVersion] = useState('');
  const [compradoras, setCompradoras] = useState<EmpresaCompradoraOpcion[]>([]), [compradora, setCompradora] = useState('');
  const [fecha, setFecha] = useState(fechaLocal);
  const [igv, setIgv] = useState('18');
  const [comentario, setComentario] = useState('');
  const [accion, setAccion] = useState<OrdenCompraAccion | null>(null);
  const [pdf, setPdf] = useState<DocumentoPrivado | null>(null);
  const [confirmarCreacion, setConfirmarCreacion] = useState(false);
  const [cargando, setCargando] = useState(true);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');
  const [mensaje, setMensaje] = useState('');
  const lock = useRef(false);
  const peticion = useRef(0);
  const detalleRef = useRef<HTMLElement>(null);

  // shortcut: agrega las rutas autorizadas por lotes; para miles de requerimientos conviene un listado servidor bajo contrato sucesor.
  const cargarOrdenes = useCallback(async () => {
    const numero = ++peticion.current;
    setCargando(true); setError('');
    try {
      let total = 0, offset = 0;
      const cotizaciones: Cotizacion[] = [], ordenesCargadas: OrdenCompra[] = [];
      do {
        const reqs = await obtenerRequerimientos({ limite: 100, offset });
        if (numero !== peticion.current) return;
        total = reqs.total;
        if (!reqs.items.length && offset < total) throw new Error('La lista de requerimientos cambió. Actualiza las órdenes.');
        const pagina = (await cargarPorGrupos(reqs.items, item => obtenerCotizacionesRequerimiento(item.id))).flatMap(r => r.items);
        if (numero !== peticion.current) return;
        cotizaciones.push(...pagina);
        ordenesCargadas.push(...(await cargarPorGrupos(pagina, item => obtenerOrdenesCompraCotizacion(item.id))).flatMap(r => r.items));
        offset += reqs.items.length;
      } while (offset < total);
      const areas = total ? null : await obtenerCatalogosRequerimiento().then(c => c.areas.length).catch(() => null);
      if (numero === peticion.current) setSinAreas(areas === 0);
      if (numero !== peticion.current) return;
      setRequerimientos(total); setAprobadas([...new Map(cotizaciones.filter(item => item.estado === 'APROBADA_PAGO').map(item => [item.id, item])).values()]);
      setOrdenes([...new Map(ordenesCargadas.map(item => [item.id, item])).values()].sort((a, b) => b.fecha_emision.localeCompare(a.fecha_emision) || b.id - a.id));
    } catch (e) { if (numero === peticion.current) { setOrdenes([]); setError(mensajeApi(e)); } }
    finally { if (numero === peticion.current) setCargando(false); }
  }, []);
  useEffect(() => { void Promise.resolve().then(cargarOrdenes); }, [cargarOrdenes]);
  useEffect(() => { if (detalle) detalleRef.current?.focus(); }, [detalle]);
  async function ejecutar(tarea: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true; setOcupado(true); setError(''); setMensaje('');
    try { await tarea(); } catch (e) { setError(mensajeApi(e)); }
    finally { lock.current = false; setOcupado(false); }
  }
  async function revisar(id: number) {
    await ejecutar(async () => {
      const [cotizacion, empresas] = await Promise.all([obtenerCotizacion(id), obtenerCompradorasCotizacion(id)]);
      setCompradoras(empresas); setCompradora('');
      if (cotizacion.estado !== 'APROBADA_PAGO') { setError('La cotización debe estar aprobada para pago antes de generar una orden.'); return; }
      setRevision(cotizacion); setFecha(fechaLocal()); setIgv('18'); setEligiendo(false);
      setVersionBase(null);
      setCantidades(Object.fromEntries(cotizacion.detalles.map(item => [item.id, String(item.cantidad_cotizada)])));
    });
  }
  function nuevaOrden() {
    setMensaje(''); setDetalle(null);
    if (aprobadas.length === 1) void revisar(aprobadas[0].id);
    else setEligiendo(true);
  }
  async function revisarVersion() {
    if (!detalle) return;
    await ejecutar(async () => {
      const cotizacion = await obtenerCotizacion(detalle.cotizacion_id);
      const items = cotizacion.detalles.filter(item => detalle.detalles.some(linea => linea.cotizacion_detalle_id === item.id));
      setRevision({ ...cotizacion, detalles: items }); setVersionBase(detalle);
      setCantidades(Object.fromEntries(detalle.detalles.map(item => [item.cotizacion_detalle_id, String(item.cantidad_ordenada)])));
      setPrecios(Object.fromEntries(detalle.detalles.map(item => [item.cotizacion_detalle_id, String(item.precio_unitario)])));
      setFecha(fechaLocal()); setIgv(String(detalle.igv_porcentaje)); setComentarioVersion('');
    });
  }
  async function crear() {
    if (!revision) return;
    if (!versionBase && !compradoras.some(e => e.id === Number(compradora) && e.completa)) { setError('Selecciona la empresa que realiza la compra con sus datos fiscales completos.'); return; }
    await ejecutar(async () => {
      const datos = {
        fecha_emision: fecha, igv_porcentaje: Number(igv), datos_pdf: versionBase?.datos_pdf ?? {},
        condiciones_generales: versionBase?.condiciones_generales, condiciones_pago: versionBase?.condiciones_pago,
        plazo_entrega: versionBase?.plazo_entrega, garantia: versionBase?.garantia, lugar_entrega: versionBase?.lugar_entrega,
        detalles: revision.detalles.map(item => ({ cotizacion_detalle_id: item.id, cantidad: Number(cantidades[item.id]), descripcion: versionBase?.detalles.find(linea => linea.cotizacion_detalle_id === item.id)?.descripcion ?? item.descripcion, ...(versionBase ? { precio_unitario: Number(precios[item.id]) } : {}) })),
      };
      const nueva = versionBase ? await crearVersionOrden(versionBase.id, { ...datos, comentario_version: comentarioVersion }) : await crearOrdenCompra(revision.id, { ...datos, empresa_compradora_id: Number(compradora) });
      setConfirmarCreacion(false); setRevision(null); setDetalle(nueva);
      await cargarOrdenes(); setMensaje('Orden creada. Revisa el detalle antes de enviarla a aprobación.');
    });
  }
  async function confirmarAccion() {
    if (!detalle || !accion) return;
    await ejecutar(async () => {
      await ejecutarAccionOrden(detalle.id, accion, comentario);
      setAccion(null); setComentario('');
      setDetalle(await obtenerOrdenCompra(detalle.id)); await cargarOrdenes();
      setMensaje('Estado actualizado correctamente.');
    });
  }
  const gestion = ['ADMIN', 'ALMACEN', 'HSE'].includes(usuario?.rol ?? '');
  const [aceptacionInterna, setAceptacionInterna] = useState(false);
  useEffect(() => { void aceptacionInternaDisponible().then(setAceptacionInterna).catch(() => setAceptacionInterna(false)); }, []);
  const aprobador = ['ADMIN', 'CONTABILIDAD'].includes(usuario?.rol ?? '');
  const accionDisponible: OrdenCompraAccion | null = !detalle?.es_actual ? null : gestion && detalle.estado === 'BORRADOR' ? 'enviar-aprobacion' : aprobador && detalle.estado === 'PENDIENTE_APROBACION' ? 'aprobar' : gestion && detalle.estado === 'APROBADA' ? 'enviar-proveedor' : aprobador && aceptacionInterna && detalle.estado === 'ENVIADA_PROVEEDOR' ? 'registrar-aceptacion' : null;

  const visibles = ordenes.filter(item => (verHistoricas || item.es_actual) && (!estadoFiltro || item.estado === estadoFiltro));
  const estados = [...new Set(ordenes.map(item => item.estado))].sort();
  const vacio = !aprobadas.length ? sinAreas
    ? { descripcion: 'Una orden nace de un requerimiento, y tu empresa aún no tiene áreas de compra configuradas. Esa configuración todavía no está disponible en pantalla: solicítala al administrador del sistema.', accion: '', seccion: '' }
    : requerimientos === 0
    ? { descripcion: 'Una orden nace de una cotización aprobada. El primer paso es registrar un requerimiento con los materiales que necesitas.', accion: 'Crear requerimiento', seccion: 'requerimientos' }
    : { descripcion: 'Tus requerimientos aún no tienen una cotización aprobada para pago. Registra o aprueba la cotización para poder generar la orden.', accion: 'Ir a cotizaciones', seccion: 'cotizaciones' }
    : { descripcion: 'Ya tienes una cotización aprobada. Genera la primera orden con Nueva orden.', accion: '', seccion: '' };

  return <section className="ordenes-compra-card" aria-busy={ocupado}>
    <ErpPrivateFilePreview documento={pdf} onClose={() => setPdf(null)} />
    <ErpPageHeader level={2} title="Órdenes de compra" description="Revisa importes y estados, y gestiona la aprobación de cada orden." actions={<div className="ordenes-selector">
      <button type="button" className="erp-button" disabled={ocupado || cargando} onClick={() => void cargarOrdenes()}>Actualizar</button>
      {gestion && aprobadas.length > 0 && <button type="button" className="erp-button erp-button-primary" disabled={ocupado || cargando} onClick={nuevaOrden}>{ocupado ? 'Procesando…' : 'Nueva orden'}</button>}
    </div>} />
    {error && <ErpState kind="error" title="No se pudo completar la operación" description={error} />}
    {mensaje && <p role="status" className="ordenes-feedback">{mensaje}</p>}
    {eligiendo && <div className="ordenes-selector">
      <ErpField label="Cotización aprobada" required><select autoFocus disabled={ocupado} value={cotizacionId} onChange={e => setCotizacionId(e.target.value)}>
        <option value="">Selecciona una cotización</option>
        {aprobadas.map(item => <option key={item.id} value={item.id}>{item.numero ?? `Cotización #${item.id}`} · {item.proveedor}</option>)}
      </select></ErpField>
      <button type="button" className="erp-button erp-button-primary" disabled={ocupado || !cotizacionId} onClick={() => void revisar(Number(cotizacionId))}>Continuar</button>
      <button type="button" className="erp-button" disabled={ocupado} onClick={() => setEligiendo(false)}>Cancelar</button>
    </div>}
    {revision && <ErpFormSection title={versionBase ? `Nueva versión de ${versionBase.codigo}` : 'Revisión de nueva orden'} description={`${revision.proveedor} · ${revision.moneda}. El backend valida las cantidades y calcula los importes finales.`}>
      <form onSubmit={e => { e.preventDefault(); setConfirmarCreacion(true); }}>
        {versionBase ? <p>Empresa compradora: {versionBase.empresa_compradora?.razon_social ?? 'Orden histórica sin instantánea fiscal; su identidad no se completará artificialmente.'}</p> : <ErpField label="Empresa compradora" required hint="Elige la entidad jurídica que realiza la compra. No se deduce del proyecto; sus datos quedarán fijados en la orden."><select required aria-label="Empresa compradora" value={compradora} onChange={e => setCompradora(e.target.value)} disabled={ocupado}><option value="">Selecciona la empresa que compra</option>{compradoras.map(e => <option key={e.id} value={e.id} disabled={!e.completa}>{e.nombre} · {e.ruc ?? 'Sin RUC'}{!e.completa ? ' · Completar datos fiscales' : ''}</option>)}</select></ErpField>}
        {!versionBase && !compradoras.some(e => e.completa) && <p role="status">Completa los datos fiscales de una empresa activa en Maestros → Empresas antes de generar una orden.</p>}
        <div className="ordenes-selector"><ErpField label="Fecha de emisión" required><input type="date" value={fecha} onChange={e => setFecha(e.target.value)} disabled={ocupado} /></ErpField>
          <ErpField label="IGV (%)" required><input type="number" min="0" max="100" step="0.0001" value={igv} onChange={e => setIgv(e.target.value)} disabled={ocupado} /></ErpField></div>
        <ErpDataTable rows={revision.detalles} rowKey={item => item.id} caption="Productos de la cotización aprobada" columns={[
          { key: 'descripcion', label: 'Producto', render: item => item.descripcion },
          { key: 'cantidad', label: 'Cantidad', render: item => <ErpField label={`Cantidad · ${item.descripcion}`} hint={`Máximo ${formatearCantidad(item.cantidad_cotizada)} ${item.unidad}`} required><input type="number" min={esUnidadEntera(item.unidad) ? '1' : '0.0001'} max={String(item.cantidad_cotizada)} step={esUnidadEntera(item.unidad) ? '1' : '0.0001'} disabled={ocupado} value={cantidades[item.id] ?? ''} onChange={e => setCantidades(actual => ({ ...actual, [item.id]: e.target.value }))} /></ErpField> },
          { key: 'precio', label: 'Precio unitario', render: item => versionBase ? <ErpField label={`Precio · ${item.descripcion}`} required><input type="number" min="0" step="0.000001" disabled={ocupado} value={precios[item.id] ?? ''} onChange={e => setPrecios(actual => ({ ...actual, [item.id]: e.target.value }))} /></ErpField> : dinero(item.precio_unitario, revision.moneda) },
          { key: 'subtotal', label: 'Subtotal cotizado', render: item => dinero(item.subtotal, revision.moneda) },
        ]} />
        {versionBase && <ErpField label="Motivo de la nueva versión" required><textarea maxLength={3000} value={comentarioVersion} disabled={ocupado} onChange={e => setComentarioVersion(e.target.value)} /></ErpField>}
        <div className="ordenes-selector"><button type="submit" className="erp-button erp-button-primary" disabled={ocupado}>{versionBase ? 'Generar versión' : 'Generar orden'}</button><button type="button" className="erp-button" disabled={ocupado} onClick={() => setRevision(null)}>Cancelar revisión</button></div>
      </form>
    </ErpFormSection>}
    {cargando ? <ErpState kind="loading" title="Cargando órdenes…" /> : !error && !ordenes.length ? <div className="ordenes-vacio">
      <ErpState kind="empty" title="Aún no hay órdenes de compra" description={gestion ? vacio.descripcion : 'Aquí verás las órdenes cuando un usuario autorizado las genere.'} />
      {gestion && vacio.accion && <button type="button" className="erp-button erp-button-primary" onClick={() => onIrA?.(vacio.seccion)}>{vacio.accion}</button>}
    </div> : !error && <>
      <div className="ordenes-selector">
        <ErpField label="Estado"><select value={estadoFiltro} onChange={e => setEstadoFiltro(e.target.value)}><option value="">Todos los estados</option>{estados.map(item => <option key={item} value={item}>{item.replaceAll('_', ' ')}</option>)}</select></ErpField>
        {ordenes.some(item => !item.es_actual) && <label><input type="checkbox" checked={verHistoricas} onChange={e => setVerHistoricas(e.target.checked)} /> Ver versiones anteriores</label>}
      </div>
      <ErpDataTable rows={visibles} rowKey={item => item.id} caption="Órdenes de compra" searchLabel="Buscar código, proveedor o requerimiento" searchText={item => `${item.codigo} ${item.proveedor} ${item.requerimiento_codigo} ${item.estado}`} columns={[
        { key: 'codigo', label: 'Código', render: item => <>{item.codigo}{item.version > 1 || !item.es_actual ? ` · v${item.version}${item.es_actual ? '' : ' (anterior)'}` : ''}<small className="ordenes-meta">{item.requerimiento_codigo}</small></>, value: item => item.codigo },
        { key: 'proveedor', label: 'Proveedor', render: item => item.proveedor, value: item => item.proveedor },
        { key: 'fecha', label: 'Fecha', render: item => item.fecha_emision, value: item => item.fecha_emision },
        { key: 'estado', label: 'Estado', render: item => <ErpStatusBadge tone={['APROBADA', 'ACEPTADA_PROVEEDOR'].includes(item.estado) ? 'success' : ['PENDIENTE_APROBACION', 'OBSERVADA_PROVEEDOR'].includes(item.estado) ? 'warning' : 'neutral'}>{item.estado.replaceAll('_', ' ')}</ErpStatusBadge> },
        { key: 'total', label: 'Importe', render: item => dinero(item.total, item.moneda) },
        { key: 'accion', label: 'Acciones', render: item => <button type="button" className="erp-button" disabled={ocupado} onClick={() => void ejecutar(async () => { setDetalle(await obtenerOrdenCompra(item.id)); })}>Ver detalle</button> },
      ]} />
    </>}
    {detalle && <section ref={detalleRef} tabIndex={-1} className="ordenes-detalle" aria-label={`Detalle ${detalle.codigo}`}>
      <ErpFormSection title={`${detalle.codigo} · Versión ${detalle.version}`} description={`${detalle.proveedor} · RUC ${detalle.proveedor_ruc ?? 'No registrado'} · ${detalle.estado.replaceAll('_', ' ')}`}>
        <dl className="ordenes-resumen">
          <div><dt>Empresa compradora</dt><dd>{detalle.empresa_compradora ? `${detalle.empresa_compradora.razon_social} · RUC ${detalle.empresa_compradora.ruc}` : 'Orden histórica sin instantánea fiscal'}</dd></div>
          <div><dt>Requerimiento</dt><dd>{detalle.requerimiento_codigo}</dd></div><div><dt>Proyecto</dt><dd>{detalle.proyecto ?? 'Sin proyecto'}</dd></div>
          <div><dt>Almacén destino</dt><dd>{detalle.almacen_destino_codigo}</dd></div><div><dt>Fecha</dt><dd>{detalle.fecha_emision}</dd></div>
          <div><dt>Subtotal</dt><dd>{dinero(detalle.subtotal, detalle.moneda)}</dd></div><div><dt>IGV ({detalle.igv_porcentaje}%)</dt><dd>{dinero(detalle.igv_monto, detalle.moneda)}</dd></div><div><dt>Total</dt><dd>{dinero(detalle.total, detalle.moneda)}</dd></div>
        </dl>
        <ErpDataTable rows={detalle.detalles} rowKey={item => item.id} caption="Detalle de productos de la orden" columns={[
          { key: 'producto', label: 'Producto', render: item => item.descripcion },
          { key: 'cantidad', label: 'Cantidad ordenada', render: item => `${formatearCantidad(item.cantidad_ordenada)} ${item.unidad}` },
          { key: 'precio', label: 'Precio unitario', render: item => dinero(item.precio_unitario, detalle.moneda) },
          { key: 'subtotal', label: 'Subtotal', render: item => dinero(item.subtotal, detalle.moneda) },
        ]} />
        {detalle.condiciones_pago && <p>Condiciones de pago: {detalle.condiciones_pago}</p>}
        {detalle.lugar_entrega && <p>Lugar de entrega: {detalle.lugar_entrega}</p>}
        {detalle.observacion && <p>Observación: {detalle.observacion}</p>}
        {aprobador && <PagosOrden orden={detalle} />}
        <div className="ordenes-selector">
          <button type="button" className="erp-button" disabled={ocupado} onClick={() => setPdf({ nombre: `${detalle.codigo}.pdf`, cargar: () => obtenerPdfOrden(detalle.id) })}>Ver PDF</button>
          {accionDisponible && <button type="button" className="erp-button erp-button-primary" disabled={ocupado} onClick={() => { setComentario(''); setAccion(accionDisponible); }}>{etiquetas[accionDisponible]}</button>}
          {gestion && detalle.es_actual && detalle.estado === 'OBSERVADA_PROVEEDOR' && <button type="button" className="erp-button erp-button-primary" disabled={ocupado} onClick={() => void revisarVersion()}>Preparar nueva versión</button>}
          <button type="button" className="erp-button" disabled={ocupado} onClick={() => setDetalle(null)}>Cerrar detalle</button>
        </div>
      </ErpFormSection>
    </section>}
    <ErpConfirmationDialog open={confirmarCreacion} title="Generar orden de compra" destructive={false} busy={ocupado} confirmLabel="Confirmar generación" onCancel={() => setConfirmarCreacion(false)} onConfirm={() => void crear()}>
      <p>Se generará {versionBase ? `una nueva versión de ${versionBase.codigo}` : 'una orden'} para {revision?.proveedor}, moneda {revision?.moneda}, fecha {fecha} e IGV {igv}%.</p>
      <ul>{revision?.detalles.map(item => <li key={item.id}>{item.descripcion}: {cantidades[item.id]} {item.unidad}{versionBase ? ` · Precio ${precios[item.id]} ${revision.moneda}` : ''}</li>)}</ul>
      {error && <p role="alert">{error}</p>}
    </ErpConfirmationDialog>
    <ErpConfirmationDialog open={!!accion} title={accion ? etiquetas[accion] : 'Confirmar acción'} destructive={false} busy={ocupado} onCancel={() => setAccion(null)} onConfirm={() => void confirmarAccion()}>
      <p>{detalle?.codigo} · {detalle && dinero(detalle.total, detalle.moneda)}. Confirma el cambio de estado de esta orden.</p>
      <ErpField label="Comentario de auditoría" hint="Opcional. Máximo 3000 caracteres."><textarea maxLength={3000} value={comentario} onChange={e => setComentario(e.target.value)} disabled={ocupado} /></ErpField>
      {error && <p role="alert">{error}</p>}
    </ErpConfirmationDialog>
  </section>;
}
