import { useEffect, useRef, useState } from 'react';
import { consultarProductosRequerimiento, crearRequerimiento, obtenerCatalogosRequerimiento } from '../../api/requerimientos';
import { ErpPagination } from '../erp/ErpDataTable';
import { listarProyectos } from '../../api/proyectos';
import { mensajeApi } from '../../api/client';
import type { Proyecto } from '../../types/proyecto';
import type { Requerimiento } from '../../types/requerimiento';
import { esUnidadEntera, formatearCantidad } from '../../utils/cantidades';
import { ErpField, ErpFormSection } from '../erp/ErpForm';
import { ErpConfirmationDialog, ErpState } from '../erp/ErpFeedback';
import { useErpConfirmation } from '../erp/useErpConfirmation';
import { CompraCombobox } from './CompraCombobox';
import './NuevoRequerimiento.css';

interface Almacen { codigo: string; nombre: string; total_productos: number }
interface Area { codigo: string; nombre: string; almacenes: Almacen[]; puede_pedir?: boolean }
interface Producto { id: number; codigo: string; descripcion: string; unidad: string; marca: string | null }
interface Detalle extends Producto { cantidad: string }
interface Revision { area: string; almacen: string; proyecto: string; fecha: string; observacion: string; detalles: Detalle[] }
interface Props { onGuardado: (result: Requerimiento) => void; onVolver: () => void }
const fechaLocal = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);

export function NuevoRequerimiento({ onGuardado, onVolver }: Props) {
  const [catalogos, setCatalogos] = useState<Area[]>([]), [proyectos, setProyectos] = useState<Proyecto[]>([]);
  const [area, setArea] = useState(''), [almacen, setAlmacen] = useState(''), [proyecto, setProyecto] = useState('');
  const [fecha, setFecha] = useState(fechaLocal), initialDate = useRef(fecha);
  const [observacion, setObservacion] = useState(''), [buscar, setBuscar] = useState('');
  const [productos, setProductos] = useState<Producto[]>([]), [detalles, setDetalles] = useState<Detalle[]>([]);
  const [paginaProductos, setPaginaProductos] = useState(1), [totalProductos, setTotalProductos] = useState(0);
  const [cargando, setCargando] = useState(true), [buscando, setBuscando] = useState(false), [procesando, setProcesando] = useState(false), [confirmando, setConfirmando] = useState(false);
  const [error, setError] = useState(''), [errorCatalogos, setErrorCatalogos] = useState(''), [errorProductos, setErrorProductos] = useState('');
  const [version, setVersion] = useState(0), [versionProductos, setVersionProductos] = useState(0), [revision, setRevision] = useState<Revision | null>(null);
  const lock = useRef(false), errorRef = useRef<HTMLDivElement>(null), revisarRef = useRef<HTMLButtonElement>(null), formRef = useRef<HTMLFormElement>(null);
  const { request, dialog } = useErpConfirmation();
  useEffect(() => {
    let vigente = true;
    Promise.all([obtenerCatalogosRequerimiento(), listarProyectos({ soloActivos: true })]).then(([datos, lista]) => { if (vigente) { setCatalogos(((datos.areas ?? []) as Area[]).filter(a => a.puede_pedir !== false)); setProyectos(lista); } })
      .catch(e => { if (vigente) setErrorCatalogos(mensajeApi(e, 'No se pudieron cargar áreas, almacenes y proyectos.')); }).finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [version]);
  useEffect(() => {
    if (!area || !almacen || !buscar.trim()) return;
    let vigente = true;
    const timer = window.setTimeout(() => {
      setBuscando(true);
      consultarProductosRequerimiento(area, almacen, buscar.trim(), paginaProductos).then(lista => { if (vigente) { setProductos(lista.items); setTotalProductos(lista.total); } })
        .catch(e => { if (vigente) { setProductos([]); setErrorProductos(mensajeApi(e, 'No se pudieron buscar los productos.')); } }).finally(() => { if (vigente) setBuscando(false); });
    }, 250);
    return () => { vigente = false; window.clearTimeout(timer); };
  }, [area, almacen, buscar, versionProductos, paginaProductos]);
  useEffect(() => { if (error && !revision) errorRef.current?.focus(); }, [error, revision]);
  const almacenes = catalogos.find(item => item.codigo === area)?.almacenes ?? [];
  const nombreArea = catalogos.find(item => item.codigo === area)?.nombre ?? area;
  const nombreAlmacen = almacenes.find(item => item.codigo === almacen)?.nombre ?? almacen;
  async function cambiarContexto(tipo: 'area' | 'almacen', valor: string) {
    if (lock.current || (tipo === 'area' ? area : almacen) === valor) return;
    lock.current = true; setConfirmando(true);
    try {
      if (detalles.length && !await request({ title: 'Cambiar contexto de la solicitud', confirmLabel: 'Cambiar y quitar productos', body: <p>Los {detalles.length} productos de {nombreArea} / {nombreAlmacen} se quitarán al cambiar {tipo === 'area' ? 'el área' : 'el almacén'}. Los demás campos se conservan.</p> })) return;
      if (tipo === 'area') { setArea(valor); setAlmacen(''); } else setAlmacen(valor);
      setDetalles([]); setBuscar(''); setProductos([]); setErrorProductos(''); setBuscando(false); setError('');
    } finally { lock.current = false; setConfirmando(false); }
  }
  async function volver() {
    if (lock.current || revision) return;
    const dirty = !!(area || almacen || proyecto || observacion || detalles.length || buscar || fecha !== initialDate.current);
    lock.current = true; setConfirmando(true);
    try { if (!dirty || await request({ title: 'Descartar cambios de la solicitud', confirmLabel: 'Volver al listado', body: <p>Los datos de esta solicitud aún no se han guardado. Si vuelves al listado se descartarán.</p> })) onVolver(); }
    finally { lock.current = false; setConfirmando(false); }
  }
  function revisar() {
    if (lock.current || revision || cargando || errorCatalogos) return;
    setError('');
    if (!area || !almacen || !fecha || !detalles.length) { setError('Selecciona área, almacén, fecha y al menos un producto.'); return; }
    const invalido = detalles.find(item => !item.cantidad.trim() || !Number.isFinite(Number(item.cantidad)) || Number(item.cantidad) <= 0 || (esUnidadEntera(item.unidad) ? !Number.isInteger(Number(item.cantidad)) : !/^\d+(\.\d{1,2})?$/.test(item.cantidad)));
    if (invalido) { setError(`Revisa la cantidad de ${invalido.codigo}: debe ser mayor que cero y ${esUnidadEntera(invalido.unidad) ? 'entera' : 'tener como máximo dos decimales'}.`); return; }
    if (!formRef.current?.checkValidity()) { setError('Revisa los campos obligatorios y sus formatos.'); return; }
    setRevision({ area, almacen, proyecto, fecha, observacion: observacion.trim(), detalles: detalles.map(item => ({ ...item })) });
  }
  async function guardar() {
    if (!revision || lock.current) return;
    lock.current = true; setProcesando(true); setError('');
    try {
      const result: Requerimiento = await crearRequerimiento({ area_codigo: revision.area, almacen_codigo: revision.almacen, fecha: revision.fecha, proyecto_id: revision.proyecto ? Number(revision.proyecto) : null, obra_frente: null, observacion: revision.observacion || null, detalles: revision.detalles.map(item => ({ producto_id: item.id, cantidad: Number(item.cantidad) })) });
      onGuardado(result);
    } catch (e) { setError(mensajeApi(e, 'No se pudo guardar el requerimiento. Los datos permanecen en el formulario.')); }
    finally { lock.current = false; setProcesando(false); }
  }
  return <section className="nuevo-requerimiento-card" aria-busy={procesando}>
    {dialog}
    <header className="req-new-header"><div><h2 tabIndex={-1}>Nuevo requerimiento</h2><p>Prepara los productos y revisa la solicitud antes de guardar.</p></div><button type="button" className="erp-button" disabled={procesando || confirmando || revision !== null} onClick={() => void volver()}>Volver al listado</button></header>
    {error && !revision && <div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="Revisa la solicitud" description={error} /></div>}
    {cargando ? <ErpState kind="loading" title="Cargando catálogos autorizados…" /> : errorCatalogos ? <ErpState kind="error" title="No se pudo cargar el formulario" description={errorCatalogos} onRetry={() => { setErrorCatalogos(''); setCargando(true); setVersion(value => value + 1); }} /> : <form ref={formRef} noValidate onSubmit={e => { e.preventDefault(); revisar(); }}>
      <fieldset disabled={procesando || confirmando || revision !== null} className="nuevo-requerimiento-fields"><legend className="sr-only">Datos de la nueva solicitud</legend>
        <ErpFormSection title="01 — Datos de la solicitud" description="El almacén y sus productos dependen del área seleccionada."><div className="nuevo-requerimiento-grid">
          <ErpField label="Área" required hint={catalogos.length ? undefined : 'Tu empresa aún no tiene áreas de compra configuradas; esta configuración todavía no está disponible en pantalla. Solicítala al administrador del sistema.'}><select value={area} onChange={e => void cambiarContexto('area', e.target.value)}><option value="">Seleccionar área</option>{catalogos.map(item => <option key={item.codigo} value={item.codigo}>{item.nombre}</option>)}</select></ErpField>
          <ErpField label="Almacén" required><select value={almacen} disabled={!area} onChange={e => void cambiarContexto('almacen', e.target.value)}><option value="">Seleccionar almacén</option>{almacenes.map(item => <option key={item.codigo} value={item.codigo}>{item.nombre}</option>)}</select></ErpField>
          <ErpField label="Proyecto" hint="Opcional. Proyectos activos autorizados."><select value={proyecto} onChange={e => setProyecto(e.target.value)}><option value="">Sin proyecto</option>{proyectos.map(item => <option key={item.id} value={item.id}>{item.nombre}</option>)}</select></ErpField>
          <ErpField label="Fecha" required><input type="date" value={fecha} onChange={e => setFecha(e.target.value)} /></ErpField>
        </div></ErpFormSection>
        <ErpFormSection title="02 — Seleccionar productos" description="Busca por código, descripción o marca. Selecciona con clic o con flechas y Enter.">
          <fieldset className="req-product-selector" disabled={!area || !almacen}><legend className="sr-only">Catálogo de productos</legend><CompraCombobox label="Buscar productos" requireQuery placeholder="Código, descripción o marca" value={buscar} loading={buscando} error={errorProductos || undefined}
            pagination={<ErpPagination page={paginaProductos} pages={Math.ceil(totalProductos / 50)} total={totalProductos} disabled={buscando} onChange={p => { setPaginaProductos(p); setBuscando(true); }} />}
            onChange={value => { const query = value.slice(0, 100); setPaginaProductos(1); setBuscar(query); setProductos([]); setErrorProductos(''); setBuscando(!!query.trim()); }}
            options={productos.map(item => ({ id: item.id, label: `${item.codigo} · ${item.descripcion}`, detail: `${item.marca || 'Sin marca'} · ${item.unidad}`, disabled: detalles.some(d => d.id === item.id) }))}
            onSelect={id => { if (lock.current) return; const item = productos.find(item => item.id === id); if (item) setDetalles(actual => actual.some(d => d.id === id) ? actual : [...actual, { ...item, cantidad: '1' }]); setBuscar(''); setProductos([]); setBuscando(false); setError(''); }} /></fieldset>
          {!area || !almacen ? <p className="req-help">Selecciona área y almacén para buscar sus productos habilitados.</p> : errorProductos && <ErpState kind="error" title="No se pudo buscar" description={errorProductos} onRetry={() => { setErrorProductos(''); setBuscando(true); setVersionProductos(value => value + 1); }} />}
        </ErpFormSection>
        <ErpFormSection title="03 — Productos solicitados" description="UND y PAR: cantidades enteras. Otras unidades: hasta dos decimales.">
          <div className="erp-table-scroll" role="region" aria-label="Productos solicitados" tabIndex={0}><table className="erp-table req-selected-table"><caption>Detalle de la solicitud</caption><thead><tr><th scope="col">Código</th><th scope="col">Descripción</th><th scope="col">Unidad</th><th scope="col">Cantidad</th><th scope="col">Quitar</th></tr></thead><tbody>{!detalles.length ? <tr><td colSpan={5}>Aún no has seleccionado productos.</td></tr> : detalles.map(item => <tr key={item.id}><td>{item.codigo}</td><td>{item.descripcion}</td><td>{item.unidad}</td><td><ErpField label={`Cantidad de ${item.codigo}`} required><input type="number" min={esUnidadEntera(item.unidad) ? '1' : '0.01'} step={esUnidadEntera(item.unidad) ? '1' : '0.01'} value={item.cantidad} onChange={e => { const value = e.target.value; setDetalles(actual => actual.map(d => d.id === item.id ? { ...d, cantidad: value } : d)); setError(''); }} /></ErpField></td><td><button type="button" className="erp-button" aria-label={`Quitar ${item.codigo}`} onClick={() => setDetalles(actual => actual.filter(d => d.id !== item.id))}>Quitar</button></td></tr>)}</tbody></table></div>
          <ErpField label="Observación" hint="Opcional."><textarea rows={2} maxLength={2000} value={observacion} onChange={e => setObservacion(e.target.value)} /></ErpField>
        </ErpFormSection>
      </fieldset>
      <div className="req-sticky-actions"><span><strong>{detalles.length}</strong> productos seleccionados</span><button ref={revisarRef} type="submit" className="erp-button erp-button-primary" disabled={procesando || confirmando || revision !== null}>Revisar solicitud</button></div>
    </form>}
    <ErpConfirmationDialog open={revision !== null} title="Revisar solicitud" destructive={false} busy={procesando} cancelLabel="Volver a editar" confirmLabel="Guardar requerimiento" onConfirm={() => void guardar()} onCancel={() => { if (!lock.current) { setRevision(null); setError(''); requestAnimationFrame(() => revisarRef.current?.focus({ preventScroll: true })); } }}>
      {revision && <div className="req-create-review"><p><strong>{nombreArea} / {nombreAlmacen}</strong> · {revision.fecha}</p><p>Proyecto: {proyectos.find(item => item.id === Number(revision.proyecto))?.nombre || 'Sin proyecto'}</p><ul>{revision.detalles.map(item => <li key={item.id}>{item.codigo} · {item.descripcion}: {formatearCantidad(item.cantidad)} {item.unidad}</li>)}</ul><p>Observación: {revision.observacion || 'Sin observaciones'}</p><p>Se guardará como BORRADOR. El envío a Compras requiere una acción posterior.</p>{error && <ErpState kind="error" title="No se pudo guardar" description={error} />}{procesando && <p role="status">Guardando requerimiento…</p>}</div>}
    </ErpConfirmationDialog>
  </section>;
}
