import { useCallback, useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { Image as ImageIcon } from 'lucide-react';
import { archivoAdjunto, listarAdjuntos, subirAdjunto } from '../api/adjuntosOperativos';
import type { AdjuntoOperativo, EntidadAdjunto, ListadoAdjuntos } from '../api/adjuntosOperativos';
import { listarMovimientos } from '../api/movimientos';
import { listarProyectos } from '../api/proyectos';
import type { Proyecto } from '../types/proyecto';
import type { MovimientoListado, MovimientoResumen } from '../types/movimiento';
import { mensajeApi } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { ErpDataTable, ErpPagination } from './erp/ErpDataTable';
import { ErpState, ErpStatusBadge } from './erp/ErpFeedback';
import { ErpField, ErpFormActions } from './erp/ErpForm';
import { ErpTaskDialog } from './erp/ErpTaskDialog';
import { ErpPrivateFilePreview } from './erp/ErpPrivateFilePreview';
import './AdjuntosOperativos.css';

type Estado = { busy: boolean; dirty: boolean };
type ArchivoVista = { url: string; name: string; mime: string };
type Props = { entidad: EntidadAdjunto; id: number; nombre: string; onStatus?: (state: Estado) => void };
// Internal document classes for operation evidence; recorded in the existing description (no schema change).
const TIPOS_EVIDENCIA = ['Guía de remisión', 'Documento de transporte', 'Acta o cargo de entrega', 'Copia de comprobante', 'Orden de compra', 'Evidencia fotográfica', 'Otro documento'];
const tamano = (n: number) => `${(n / 1024).toLocaleString('es-PE', { maximumFractionDigits: 1 })} KB`;

export function PanelAdjuntosOperativos({ entidad, id, nombre, onStatus }: Props) {
  const [response, setResponse] = useState<{ data?: ListadoAdjuntos; error?: string }>();
  const [revision, setRevision] = useState(0), [archivo, setArchivo] = useState<File | null>(null);
  const [descripcion, setDescripcion] = useState(''), [reemplaza, setReemplaza] = useState(''), [tipo, setTipo] = useState('');
  const [busy, setBusy] = useState(false), [progreso, setProgreso] = useState<number | null>(null);
  const [error, setError] = useState(''), [aviso, setAviso] = useState(''), [preview, setPreview] = useState<ArchivoVista | null>(null);
  const lock = useRef(false), mounted = useRef(true), input = useRef<HTMLInputElement>(null);
  const foto = entidad === 'productos', dirty = !!archivo || !!descripcion || !!reemplaza || !!tipo;
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  useEffect(() => { onStatus?.({ busy, dirty }); }, [busy, dirty, onStatus]);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview.url); }, [preview]);
  useEffect(() => {
    const controller = new AbortController();
    listarAdjuntos(entidad, id, true, controller.signal).then(data => { if (!controller.signal.aborted) setResponse({ data }); })
      .catch(e => { if (!controller.signal.aborted) setResponse({ error: mensajeApi(e) }); });
    return () => controller.abort();
  }, [entidad, id, revision]);
  function actualizar() { setResponse(undefined); setRevision(n => n + 1); }
  async function subir(event: FormEvent) {
    event.preventDefault(); if (lock.current || !archivo || !response?.data?.puede_subir) return;
    setError(''); setAviso('');
    if (!archivo.size || archivo.size > 10 * 1024 * 1024) { setError('Selecciona un archivo con contenido de hasta 10 MB.'); return; }
    if (!(foto ? /\.(png|jpg|jpeg)$/i : /\.(pdf|png|jpg|jpeg)$/i).test(archivo.name)) { setError(foto ? 'Selecciona una fotografía JPG o PNG.' : 'Selecciona un PDF o una imagen JPG o PNG.'); return; }
    lock.current = true; setBusy(true); setProgreso(null);
    try {
      const texto = (tipo ? `${tipo}${descripcion.trim() ? ' · ' + descripcion.trim() : ''}` : descripcion).slice(0, 200);
      const result = await subirAdjunto(entidad, id, archivo, texto, reemplaza ? Number(reemplaza) : undefined, setProgreso);
      if (!mounted.current) return;
      setAviso(`Archivo guardado: ${result.nombre_original}.${reemplaza ? ' La versión anterior permanece en el historial.' : ''}`);
      setArchivo(null); setDescripcion(''); setReemplaza(''); setTipo(''); if (input.current) input.current.value = '';
      actualizar();
    } catch (e) { if (mounted.current) { setError(mensajeApi(e, 'No se confirmó la carga. Actualiza el historial antes de reintentar.')); actualizar(); } }
    finally { lock.current = false; if (mounted.current) { setBusy(false); setProgreso(null); } }
  }
  async function abrir(item: AdjuntoOperativo, descargar: boolean) {
    if (lock.current) return; lock.current = true; setBusy(true); setError('');
    try {
      const blob = await archivoAdjunto(entidad, item.id, descargar); if (!mounted.current) return;
      const url = URL.createObjectURL(blob);
      if (descargar) {
        const link = document.createElement('a'); link.href = url; link.download = item.nombre_original.replace(/[\\/:*?"<>|]/g, '_'); link.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 60000);
      } else setPreview({ url, name: item.nombre_original, mime: blob.type.split(';')[0] || item.mime_type });
    } catch (e) { if (mounted.current) setError(mensajeApi(e, 'El archivo no está disponible. Actualiza el historial o informa al responsable.')); }
    finally { lock.current = false; if (mounted.current) setBusy(false); }
  }
  return <section className="adjuntos-operativos adjuntos-panel" aria-label={`Archivos de ${nombre}`}>
    <ErpPrivateFilePreview file={preview} onClose={() => setPreview(null)} />
    <p>{foto ? 'Fotografías privadas del producto.' : 'Evidencias internas de la operación; no representan aceptación de SUNAT.'} Los reemplazos conservan los archivos anteriores.</p>
    {error && <ErpState kind="error" title="No se pudo completar la operación" description={error} />}
    {aviso && <p role="status">{aviso}</p>}
    {!response ? <ErpState kind="loading" title="Consultando archivos autorizados…" /> : response.error ? <ErpState kind="error" title="Archivos no disponibles" description={response.error} onRetry={actualizar} /> : <>
      {response.data?.puede_subir ? <form onSubmit={event => void subir(event)} className="adjuntos-form">
        <fieldset disabled={busy}>
          <ErpField label={foto ? 'Fotografía del producto' : 'Archivo de evidencia'} required hint={`${foto ? 'JPG o PNG' : 'PDF, JPG o PNG'} · hasta 10 MB. Imágenes de hasta 20 megapíxeles.`}>
            <input ref={input} type="file" required accept={foto ? '.jpg,.jpeg,.png' : '.pdf,.jpg,.jpeg,.png'} onChange={event => { setArchivo(event.target.files?.[0] || null); setError(''); }} />
          </ErpField>
          {!foto && <ErpField label="Tipo de documento" hint="Documento interno de la operación; no es un comprobante aceptado por SUNAT."><select value={tipo} onChange={event => setTipo(event.target.value)}>
            <option value="">Sin clasificar</option>{TIPOS_EVIDENCIA.map(value => <option key={value}>{value}</option>)}
          </select></ErpField>}
          <ErpField label="Descripción del archivo"><input value={descripcion} maxLength={tipo ? 160 : 200} onChange={event => setDescripcion(event.target.value)} /></ErpField>
          <ErpField label="Versiones" hint="La evidencia anterior se conserva para consulta y descarga."><select value={reemplaza} onChange={event => setReemplaza(event.target.value)}>
            <option value="">Agregar archivo nuevo</option>{response.data.items.filter(item => item.activo).map(item => <option key={item.id} value={item.id}>Reemplazar: {item.nombre_original}</option>)}
          </select></ErpField>
        </fieldset>
        {archivo && <p>{archivo.name} · {tamano(archivo.size)}</p>}
        {busy && <p role="status">Procesando archivo privado…</p>}
        {busy && progreso !== null && <progress value={progreso} max={100} aria-label="Progreso de carga del adjunto" />}
        <ErpFormActions><button type="submit" className="erp-button erp-button-primary" disabled={busy || !archivo}>{reemplaza ? 'Reemplazar y conservar anterior' : foto ? 'Guardar fotografía' : 'Guardar evidencia'}</button></ErpFormActions>
      </form> : <p>Tu cuenta permite consultar los archivos. La carga requiere autorización para esta operación.</p>}
      <div className="adjuntos-actions"><h3>Archivos e historial</h3><button type="button" className="erp-button" disabled={busy} onClick={actualizar}>Actualizar archivos</button></div>
      <ErpDataTable rows={response.data?.items || []} rowKey={item => item.id} caption={`Historial de archivos de ${nombre}`} searchText={item => `${item.nombre_original} ${item.descripcion || ''}`} searchFieldLabel="Buscar archivo" columns={[
        { key: 'nombre', label: 'Archivo', render: item => <><strong>{item.nombre_original}</strong><span>{item.descripcion || 'Sin descripción'}</span><small>{tamano(item.tamano_bytes)}</small></> },
        { key: 'estado', label: 'Versión', render: item => <ErpStatusBadge tone={item.activo ? 'success' : 'neutral'}>{item.activo ? 'Actual' : 'Histórica'}</ErpStatusBadge> },
        { key: 'fecha', label: 'Registro', render: item => new Date(item.creado_en).toLocaleString('es-PE') },
        { key: 'acciones', label: 'Archivo privado', render: item => <div className="adjuntos-actions"><button type="button" className="erp-button" disabled={busy} onClick={() => void abrir(item, false)}>Vista previa</button><button type="button" className="erp-button" disabled={busy} onClick={() => void abrir(item, true)}>Descargar</button></div> },
      ]} />
    </>}
  </section>;
}

function MiniaturaProducto({ id, nombre, revision }: { id: number; nombre: string; revision: number }) {
  const [image, setImage] = useState('');
  useEffect(() => {
    const controller = new AbortController(); let url = ''; setImage('');
    void listarAdjuntos('productos', id, false, controller.signal).then(async data => {
      const foto = data.items.find(item => item.activo);
      if (!foto || controller.signal.aborted) return;
      const blob = await archivoAdjunto('productos', foto.id, false, controller.signal);
      if (!controller.signal.aborted) { url = URL.createObjectURL(blob); setImage(url); }
    }).catch(() => { /* The full dialog supplies actionable errors; retain a discreet thumbnail placeholder. */ });
    return () => { controller.abort(); if (url) URL.revokeObjectURL(url); };
  }, [id, revision]);
  return image ? <img className="adjuntos-miniatura" src={image} loading="lazy" width={44} height={44} alt={`Fotografía de ${nombre}`} onError={() => setImage('')} /> : <ImageIcon size={22} aria-hidden="true" />;
}

export function AdjuntosOperativos(props: Omit<Props, 'onStatus'>) {
  const { usuario } = useAuth();
  return <ControlAdjuntos key={`${usuario?.id}:${usuario?.tenant_id}:${props.entidad}:${props.id}`} {...props} />;
}
function ControlAdjuntos({ entidad, id, nombre }: Omit<Props, 'onStatus'>) {
  const [open, setOpen] = useState(false), [revision, setRevision] = useState(0);
  const [status, setStatus] = useState<Estado>({ busy: false, dirty: false });
  const onStatus = useCallback((value: Estado) => setStatus(value), []);
  return <>
    <button type="button" className="erp-button adjuntos-trigger" aria-label={`${entidad === 'productos' ? 'Fotografías' : 'Evidencias'} de ${nombre}`} onClick={() => { setStatus({ busy: false, dirty: false }); setOpen(true); }}>
      {entidad === 'productos' && <MiniaturaProducto id={id} nombre={nombre} revision={revision} />}{entidad === 'productos' ? 'Fotografía' : 'Evidencias'}
    </button>
    {open && <ErpTaskDialog title={`${entidad === 'productos' ? 'Fotografías' : 'Evidencias'} · ${nombre}`} description="Archivos privados asociados al registro seleccionado." busy={status.busy} dirty={status.dirty} wide discardDescription="Se descartará la selección del archivo sin guardar. Los archivos ya registrados permanecerán en el historial." onClose={() => { setOpen(false); setRevision(n => n + 1); }}>
      <PanelAdjuntosOperativos entidad={entidad} id={id} nombre={nombre} onStatus={onStatus} />
    </ErpTaskDialog>}
  </>;
}

const tipos = { compras: 'COMPRA', entregas: 'ENTREGA', devoluciones: 'DEVOLUCION' };
export function EvidenciasOperaciones({ entidad, etiqueta }: { entidad: keyof typeof tipos; etiqueta?: string }) {
  const [open, setOpen] = useState(false), [selected, setSelected] = useState<MovimientoResumen | null>(null);
  const [status, setStatus] = useState<Estado>({ busy: false, dirty: false });
  const onStatus = useCallback((value: Estado) => setStatus(value), []);
  return <>
    <button type="button" className="erp-button" onClick={() => { setOpen(true); setSelected(null); setStatus({ busy: false, dirty: false }); }}>{etiqueta ?? `Consultar evidencias de ${entidad}`}</button>
    {open && <ErpTaskDialog title={selected ? `Evidencias · ${tipos[entidad]} #${selected.id}` : `Evidencias de ${entidad}`} description="Consulta operaciones existentes y sus archivos privados." busy={status.busy} dirty={status.dirty} wide discardDescription="Se descartará el archivo sin guardar. La operación y las evidencias registradas se conservan." onClose={() => setOpen(false)}>
      {selected ? <><button type="button" className="erp-button" disabled={status.busy || status.dirty} onClick={() => setSelected(null)}>Volver a las operaciones</button><PanelAdjuntosOperativos key={selected.id} entidad={entidad} id={selected.id} nombre={`${tipos[entidad]} #${selected.id}`} onStatus={onStatus} /></> : <SeleccionOperacion entidad={entidad} onSelect={setSelected} />}
    </ErpTaskDialog>}
  </>;
}
function SeleccionOperacion({ entidad, onSelect }: { entidad: keyof typeof tipos; onSelect: (row: MovimientoResumen) => void }) {
  const [query, setQuery] = useState(''), [search, setSearch] = useState(''), [page, setPage] = useState(1), [revision, setRevision] = useState(0);
  const [response, setResponse] = useState<{ data?: MovimientoListado; error?: string }>();
  type Filtros = { proyecto: string; desde: string; hasta: string };
  const vacio: Filtros = { proyecto: '', desde: '', hasta: '' };
  const [draft, setDraft] = useState<Filtros>(vacio), [filtros, setFiltros] = useState<Filtros>(vacio), [proyectos, setProyectos] = useState<Proyecto[]>([]);
  useEffect(() => { let active = true; listarProyectos().then(list => { if (active) setProyectos(list); }).catch(() => { /* Optional filter: hidden when projects are not readable. */ }); return () => { active = false; }; }, []);
  const rango = !!draft.desde && !!draft.hasta && draft.desde > draft.hasta;
  useEffect(() => {
    const controller = new AbortController(); setResponse(undefined);
    listarMovimientos({ tipo: tipos[entidad], buscar: search, pagina: page, limite: 20, proyecto_id: filtros.proyecto ? Number(filtros.proyecto) : undefined, fecha_desde: filtros.desde || undefined, fecha_hasta: filtros.hasta || undefined }, controller.signal).then(data => { if (!controller.signal.aborted) setResponse({ data }); })
      .catch(e => { if (!controller.signal.aborted) setResponse({ error: mensajeApi(e) }); });
    return () => controller.abort();
  }, [entidad, search, page, revision, filtros]);
  const rows = [...new Map(response?.data?.items.map(item => [item.id, item]) || []).values()];
  // Server-paginated: plain ERP table plus server pagination (ErpDataTable paginates complete catalogues only).
  return <div className="adjuntos-operativos adjuntos-seleccion"><form className="adjuntos-filtros" onSubmit={event => { event.preventDefault(); if (rango) return; setSearch(query.trim()); setFiltros(draft); setPage(1); setRevision(n => n + 1); }}>
      <ErpField label="Buscar operación, documento o producto"><input type="search" maxLength={100} value={query} onChange={event => setQuery(event.target.value)} /></ErpField>
      {proyectos.length > 0 && <ErpField label="Proyecto u obra"><select value={draft.proyecto} onChange={event => setDraft({ ...draft, proyecto: event.target.value })}><option value="">Todos los proyectos</option>{proyectos.map(item => <option key={item.id} value={item.id}>{item.nombre}</option>)}</select></ErpField>}
      <ErpField label="Desde"><input type="date" value={draft.desde} max={draft.hasta || undefined} onChange={event => setDraft({ ...draft, desde: event.target.value })} /></ErpField>
      <ErpField label="Hasta" error={rango ? 'La fecha final debe ser posterior a la inicial.' : undefined}><input type="date" value={draft.hasta} min={draft.desde || undefined} onChange={event => setDraft({ ...draft, hasta: event.target.value })} /></ErpField>
      <div className="adjuntos-actions"><button className="erp-button" disabled={rango}>Buscar operaciones</button><button type="button" className="erp-button" disabled={!query && !search && JSON.stringify(draft) === JSON.stringify(vacio) && JSON.stringify(filtros) === JSON.stringify(vacio)} onClick={() => { setQuery(''); setSearch(''); setDraft(vacio); setFiltros(vacio); setPage(1); }}>Limpiar filtros</button></div>
    </form>
    {!response ? <ErpState kind="loading" title="Consultando operaciones…" /> : response.error ? <ErpState kind="error" title="No se pudieron consultar las operaciones" description={response.error} onRetry={() => setRevision(n => n + 1)} /> : <>
      {rows.length === 0 ? <ErpState kind="empty" title="Sin operaciones" description={search ? 'Prueba otra búsqueda o limpia el filtro.' : `No hay operaciones de ${entidad} disponibles para tu acceso.`} /> :
        <div className="erp-table-scroll" role="region" aria-label={`Operaciones de ${entidad}`} tabIndex={0}><table className="erp-table"><caption>Operaciones de {entidad}</caption>
          <thead><tr><th scope="col">Operación</th><th scope="col">Documento</th><th scope="col">Referencia</th><th scope="col">Evidencias</th></tr></thead>
          <tbody>{rows.map(row => <tr key={row.id}>
            <td data-label="Operación">#{row.id} · {row.fecha}</td>
            <td data-label="Documento">{row.numero_documento || 'Sin número'}</td>
            <td data-label="Referencia">{row.almacen_codigo} · {row.proyecto || row.proveedor || row.descripcion}</td>
            <td data-label="Evidencias"><button type="button" className="erp-button" onClick={() => onSelect(row)}>Ver archivos #{row.id}</button></td>
          </tr>)}</tbody></table></div>}
      <ErpPagination page={page} pages={Math.ceil((response.data?.total || 0) / 20)} total={response.data?.total || 0} onChange={setPage} />
    </>}
  </div>;
}
