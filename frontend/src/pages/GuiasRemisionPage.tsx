import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { descargarXmlEnvio, listarGuias, obtenerGuia } from '../api/gre';
import { obtenerStock } from '../api/stock';
import type { GuiaGre, GuiaListado, ListadoGuias } from '../api/gre';
import { mensajeApi } from '../api/client';
import { textoUbicacion } from '../api/ubigeo';
import { ErpPageHeader, ErpState, ErpStatusBadge } from '../components/erp/ErpFeedback';
import { ErpPagination } from '../components/erp/ErpDataTable';
import { ErpField, ErpFormActions } from '../components/erp/ErpForm';
import { GreEnvioPanel } from '../components/GreEnvioPanel';
import './GuiasRemisionPage.css';

const ESTADOS: [string, string][] = [['BORRADOR', 'Borrador'], ['VALIDADA', 'Validada'], ['RESERVADA', 'Número reservado'], ['PREPARADA', 'Preparada localmente'],
  ['PENDIENTE_ENVIO', 'Pendiente de envío'], ['ENVIADA', 'Enviada oficialmente'], ['TICKET', 'Ticket recibido'], ['ACEPTADA', 'Aceptada oficialmente'],
  ['RECHAZADA', 'Rechazada oficialmente'], ['IDENTIDAD_DISCORDANTE', 'Emisor discordante']];
const FILTROS = ['buscar', 'estado', 'fecha_desde', 'fecha_hasta'] as const;
// Only authentic official answers may look "final"; local states stay neutral, a discordant issuer is a warning.
const tono = (g: GuiaListado): 'neutral' | 'success' | 'warning' | 'danger' => g.estado === 'ACEPTADA' && g.oficial ? 'success'
  : g.estado === 'RECHAZADA' && g.oficial ? 'danger' : g.estado === 'IDENTIDAD_DISCORDANTE' ? 'warning' : 'neutral';
const fecha = (v: string | null) => v ? new Date(v + (v.length === 10 ? 'T12:00:00' : '')).toLocaleDateString('es-PE') : '—';

type Maestro = Record<number, { codigo: string; descripcion: string; unidad: string }>;
type LineaFirmada = { codigo: string; descripcion: string; cantidad: string; unidad: string };
const UBL = { cac: 'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2', cbc: 'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2' };
const hijo = (e: Element | null | undefined, ns: string, tag: string) => e ? [...e.children].find(c => c.namespaceURI === ns && c.localName === tag) ?? null : null;
/** Lines exactly as signed in the prepared XML (DespatchLine); read-only, never re-generated. */
function lineasFirmadas(xml: string): LineaFirmada[] {
  const doc = new DOMParser().parseFromString(xml, 'application/xml');
  if (doc.getElementsByTagName('parsererror').length) return [];
  return [...doc.getElementsByTagNameNS(UBL.cac, 'DespatchLine')].map(l => {
    const q = hijo(l, UBL.cbc, 'DeliveredQuantity'), item = hijo(l, UBL.cac, 'Item');
    return { codigo: hijo(hijo(item, UBL.cac, 'SellersItemIdentification'), UBL.cbc, 'ID')?.textContent ?? '—', descripcion: hijo(item, UBL.cbc, 'Description')?.textContent ?? '—',
      cantidad: q?.textContent ?? '—', unidad: q?.getAttribute('unitCode') ?? '—' };
  });
}

/** Materials of the guide: current product master (may have changed) and, when prepared, the signed XML content. */
function MaterialesGuia({ guia }: { guia: GuiaGre }) {
  const [maestro, setMaestro] = useState<Maestro | null>(null), [maestroError, setMaestroError] = useState(false), [firmado, setFirmado] = useState<LineaFirmada[] | null>(null);
  useEffect(() => {
    let activo = true;
    obtenerStock({ incluir_sin_stock: true, limite: 100 }).then(d => {
      if (!activo) return; const m: Maestro = {};
      for (const i of d.items) if (!m[i.producto_id]) m[i.producto_id] = { codigo: i.codigo, descripcion: i.descripcion, unidad: i.unidad };
      setMaestro(m);
    }).catch(() => { if (activo) setMaestroError(true); });
    if (guia.estado === 'CORRELATIVO_RESERVADO') descargarXmlEnvio(guia.id).then(b => b.text()).then(x => { if (activo) setFirmado(lineasFirmadas(x)); }).catch(() => { if (activo) setFirmado(null); });
    return () => { activo = false; };
  }, [guia.id, guia.estado]);
  const detalles = guia.entrega?.detalles ?? [];
  return <div className="guias-materiales">
    <h3>Materiales del traslado</h3>
    <div className="erp-table-scroll" role="region" aria-label="Materiales de la guía" tabIndex={0}><table className="erp-table guias-tabla"><caption>Materiales registrados en la guía</caption>
      <thead><tr><th scope="col">Producto (maestro actual)</th><th scope="col">Cantidad</th><th scope="col">Unidad Kardex</th></tr></thead>
      <tbody>{detalles.map(d => { const p = maestro?.[d.producto_id]; return <tr key={d.producto_id}>
        <td data-label="Producto (maestro actual)"><strong>{p ? p.descripcion : maestroError ? 'Descripción no disponible para tu sesión' : 'Cargando…'}</strong><small>{p ? `${p.codigo} · ` : ''}ID {d.producto_id}</small></td>
        <td data-label="Cantidad">{d.cantidad}</td><td data-label="Unidad Kardex">{p?.unidad ?? '—'}</td></tr>; })}</tbody></table></div>
    {firmado && firmado.length > 0 && <>
      <h4>Contenido firmado en el XML preparado</h4>
      <p className="gre-hint">Es el contenido efectivamente firmado. Si el maestro del producto cambió después de la preparación, puede diferir de la tabla anterior.</p>
      <div className="erp-table-scroll" role="region" aria-label="Contenido firmado" tabIndex={0}><table className="erp-table guias-tabla"><caption>Líneas del XML firmado</caption>
        <thead><tr><th scope="col">Código</th><th scope="col">Descripción</th><th scope="col">Cantidad</th><th scope="col">Unidad SUNAT</th></tr></thead>
        <tbody>{firmado.map((l, i) => <tr key={i}><td data-label="Código">{l.codigo}</td><td data-label="Descripción">{l.descripcion}</td><td data-label="Cantidad">{l.cantidad}</td><td data-label="Unidad SUNAT">{l.unidad}</td></tr>)}</tbody></table></div>
    </>}
  </div>;
}

function DetalleGuia({ id, onClose }: { id: number; onClose: () => void }) {
  const [guia, setGuia] = useState<GuiaGre | null>(null), [error, setError] = useState('');
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    let activo = true; setGuia(null); setError('');
    obtenerGuia(id).then(g => { if (activo) setGuia(g); }).catch(e => { if (activo) setError(mensajeApi(e, 'No se pudo cargar la guía.')); });
    return () => { activo = false; };
  }, [id]);
  useEffect(() => { ref.current?.focus(); }, [id]);
  const punto = (p: GuiaGre['partida']) => `${p.direccion} — ${textoUbicacion(p.ubicacion)}`;
  return <section ref={ref} tabIndex={-1} className="erp-surface guias-detalle" aria-label="Detalle de la guía">
    <ErpPageHeader level={2} title={guia ? `Guía ${guia.numero ?? `#${guia.id} (sin número)`}` : 'Detalle de la guía'} description="Datos del traslado y estado de preparación offline."
      actions={<button type="button" className="erp-button" onClick={onClose}>Volver al listado</button>} />
    {error ? <ErpState kind="error" title="Guía no disponible" description={error} /> : !guia ? <ErpState kind="loading" title="Cargando guía…" /> : <>
      <dl className="guias-datos">
        <dt>Estado de la guía</dt><dd>{guia.estado.replaceAll('_', ' ')}{guia.traslado?.revision && ' · En revisión'}{guia.traslado?.envio_retenido && ' · Envío retenido'}</dd>
        <dt>Partida</dt><dd>{punto(guia.partida)}</dd>
        <dt>Llegada</dt><dd>{punto(guia.llegada)}</dd>
        <dt>Destinatario</dt><dd>{guia.destinatario.nombre}{guia.destinatario.numero_documento ? ` · ${guia.destinatario.numero_documento}` : ''}</dd>
        <dt>Transporte</dt><dd>{guia.transporte.vehiculo ? `${guia.transporte.vehiculo.placa} · ${guia.transporte.conductor?.nombres ?? ''} ${guia.transporte.conductor?.apellidos ?? ''}` : `${guia.transporte.transportista?.razon_social ?? '—'}`}</dd>
        <dt>Inicio del traslado</dt><dd>{fecha(guia.fecha_inicio_traslado ?? null)}</dd>
      </dl>
      <MaterialesGuia guia={guia} />
      {guia.traslado?.revision === 'HISTORICA' ? <p className="gre-hint" role="status">Guía anterior a la nueva versión, sin vínculo comprobable con una salida. No se opera hasta revisarla.</p> : guia.estado === 'CORRELATIVO_RESERVADO' ? <GreEnvioPanel guiaId={guia.id} numero={guia.numero} /> :
        <p className="gre-hint">La preparación del envío requiere una guía validada con número reservado.</p>}
      {guia.bloqueos_emision.length > 0 && <div className="gre-blockers"><strong>Antes de emitir:</strong><ul>{guia.bloqueos_emision.map(b => <li key={b}>{b}</li>)}</ul></div>}
    </>}
  </section>;
}

/** Persistent GRE guide consultation: list, filters, detail and offline preparation state. Never transmits to SUNAT. */
export function GuiasRemisionPage() {
  const [params, setParams] = useSearchParams();
  const [datos, setDatos] = useState<ListadoGuias | null>(null), [error, setError] = useState(''), [cargando, setCargando] = useState(true), [version, setVersion] = useState(0);
  const query = new URLSearchParams([...params].filter(([k]) => k !== 'detalle')).toString();
  const detalle = Number(params.get('detalle'));
  useEffect(() => {
    let activo = true; setCargando(true); setError('');
    const q = new URLSearchParams(query);
    listarGuias({ buscar: q.get('buscar') || undefined, estado: q.get('estado') || undefined, fecha_desde: q.get('fecha_desde') || undefined,
      fecha_hasta: q.get('fecha_hasta') || undefined, pagina: Number(q.get('pagina')) || 1, limite: 25 })
      .then(d => { if (activo) setDatos(d); }).catch(e => { if (activo) setError(mensajeApi(e, 'No se pudo cargar el listado de guías.')); })
      .finally(() => { if (activo) setCargando(false); });
    return () => { activo = false; };
  }, [query, version]);
  function filtrar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); const values = new FormData(e.currentTarget), next = new URLSearchParams();
    for (const name of FILTROS) { const v = String(values.get(name) || '').trim(); if (v) next.set(name, v); }
    if (next.get('fecha_desde') && next.get('fecha_hasta') && next.get('fecha_desde')! > next.get('fecha_hasta')!) { setError('La fecha inicial no puede ser posterior a la final.'); return; }
    setParams(next); if (next.toString() === query) setVersion(v => v + 1);
  }
  const abrir = (id: number) => { const v = new URLSearchParams(params); v.set('detalle', String(id)); setParams(v); };
  const cerrar = () => { const v = new URLSearchParams(params); v.delete('detalle'); setParams(v); };
  const pagina = (n: number) => { const v = new URLSearchParams(params); if (n === 1) v.delete('pagina'); else v.set('pagina', String(n)); v.delete('detalle'); setParams(v); };
  return <section className="erp-page guias-page">
    <ErpPageHeader module="Almacén" title="Guías de remisión" description="Consulta las guías de tu empresa, su preparación local y el XML preparado. Ninguna guía se envía a SUNAT desde este entorno."
      actions={<><Link className="erp-button" to="/almacen/entregas">Nueva entrega con guía</Link><button type="button" className="erp-button" disabled={cargando} onClick={() => setVersion(v => v + 1)}>Actualizar</button></>} />
    <p className="guias-aviso" role="note">ENTORNO PILOTO — DOCUMENTOS DE PRUEBA — NO ENVIADOS A SUNAT. «Preparada» y «Pendiente de envío» son validaciones locales, no aceptación oficial.</p>
    <form key={query} className="erp-filter-bar guias-filtros" onSubmit={filtrar}>
      <ErpField label="Serie y número o destinatario"><input name="buscar" type="search" maxLength={40} placeholder="Ej.: TPI1-00000002" defaultValue={params.get('buscar') || ''} /></ErpField>
      <ErpField label="Estado"><select name="estado" defaultValue={params.get('estado') || ''}><option value="">Todos los estados</option>{ESTADOS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></ErpField>
      <ErpField label="Traslado desde"><input name="fecha_desde" type="date" defaultValue={params.get('fecha_desde') || ''} /></ErpField>
      <ErpField label="Traslado hasta"><input name="fecha_hasta" type="date" defaultValue={params.get('fecha_hasta') || ''} /></ErpField>
      <ErpFormActions><button className="erp-button erp-button-primary" type="submit">Aplicar filtros</button><button className="erp-button" type="button" onClick={() => setParams({})}>Limpiar filtros</button></ErpFormActions>
    </form>
    {Number.isSafeInteger(detalle) && detalle > 0 && <DetalleGuia id={detalle} onClose={cerrar} />}
    {error && <ErpState kind="error" title="Revisa la consulta" description={error} />}
    {cargando ? <ErpState kind="loading" title="Cargando guías…" /> : datos && <div className="erp-surface">
      <ErpPageHeader level={2} title="Guías registradas" description={`${datos.total.toLocaleString('es-PE')} guías encontradas.`} />
      {datos.items.length === 0 ? <ErpState kind="empty" title="Sin guías" description="No hay guías para los filtros y accesos de tu sesión." /> :
        <div className="erp-table-scroll" role="region" aria-label="Guías de remisión" tabIndex={0}><table className="erp-table guias-tabla"><caption>Guías de remisión del tenant</caption>
          <thead><tr><th scope="col">Guía</th><th scope="col">Estado</th><th scope="col">Empresa remitente</th><th scope="col">Destinatario</th><th scope="col">Traslado</th><th scope="col"><span className="sr-only">Acciones</span></th></tr></thead>
          <tbody>{datos.items.map(g => <tr key={g.id} className={g.id === detalle ? 'is-selected' : ''}>
            <td data-label="Guía"><strong>{g.numero ?? 'Sin número'}</strong><small>#{g.id}</small></td>
            <td data-label="Estado"><ErpStatusBadge tone={tono(g)}>{g.estado_nombre}</ErpStatusBadge>{!g.oficial && (g.estado === 'PREPARADA' || g.estado === 'PENDIENTE_ENVIO') && <small>No enviada a SUNAT</small>}</td>
            <td data-label="Empresa remitente">{g.empresa}</td>
            <td data-label="Destinatario">{g.destinatario ?? '—'}</td>
            <td data-label="Traslado">{fecha(g.fecha_inicio_traslado)}</td>
            <td data-label="Acciones"><button type="button" className="erp-button" onClick={() => abrir(g.id)}>Ver detalle</button></td>
          </tr>)}</tbody></table></div>}
      <ErpPagination page={datos.pagina} pages={Math.max(1, Math.ceil(datos.total / datos.limite))} total={datos.total} disabled={cargando} onChange={pagina} />
    </div>}
  </section>;
}
