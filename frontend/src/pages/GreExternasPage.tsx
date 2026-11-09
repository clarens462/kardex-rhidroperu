import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, mensajeApi, obtenerArchivoApi } from '../api/client';
import { ErpField, ErpFormActions, ErpFormSection } from '../components/erp/ErpForm';
import { ErpPageHeader, ErpState, ErpStatusBadge } from '../components/erp/ErpFeedback';
import { useAuth } from '../auth/AuthContext';
import { ErpDataTable } from '../components/erp/ErpDataTable';
import type { ErpColumn } from '../components/erp/ErpDataTable';
import { ErpPrivateFilePreview } from '../components/erp/ErpPrivateFilePreview';
import type { DocumentoPrivado } from '../components/erp/ErpPrivateFilePreview';
import { descargarArchivoVerificado } from '../api/archivoPrivado';
import './MaestrosAlmacenesPage.css';

interface GreExterna { salida_registrada?: boolean; salida_ensayo_disponible?: boolean; id: number; numero: string; ruc_emisor: string; proyecto_id: number; fecha_emision: string; fecha_traslado: string; estado: string; tiene_evidencia: boolean; consulta_resultado: string | null; consulta_observacion: string | null; registrado_por_id: number; verificado_por_id: number | null; datos_traslado_completos?: boolean; situacion_fiscal?: string; pendiente_regularizacion?: boolean; salida_aprobada_por_id?: number | null }
interface Proyecto { id: number; nombre: string }
interface Producto { id: number; codigo: string; descripcion: string }
interface Campo { estado: 'COINCIDE' | 'DISCREPA' | 'NO_VERIFICADO' | 'NO_APLICA'; registrado: unknown; documento: unknown; motivo?: string }
interface Documento { id: number; tipo: string; formato: string; sha256: string; origen: string; creado_en: string; cotejo: { resultado: string; campos: Record<string, Campo>; discrepancias: string[]; no_verificados: string[] } | null }
interface Evento { id: number; tipo: string; fecha_evento: string; motivo_codigo: string; motivo: string; responsable_externo: string; alcance: string | null; campos: string[] | null; situacion_stock: string; movimiento_id: number | null; referencia_tipo: string | null; referencia_id: number | null; registrado_por_id: number }
interface Lugar { ubigeo: string; departamento: string; provincia: string; distrito: string; observacion: string | null }
interface PuntoVista { ubigeo: string; direccion: string; establecimiento?: string | null; lugar?: Lugar | null }
interface Parte { tipo_documento: string; documento: string; nombre: string }
interface TrasladoVista { motivo: string; motivo_nombre?: string | null; motivo_descripcion: string | null; modalidad: string; vehiculo_m1_l: boolean; destinatario: { nombre: string; documento: string }; proveedor?: Parte | null; comprador?: Parte | null; partida: PuntoVista | null; llegada: PuntoVista | null; peso_bruto: string; unidad_peso: string; transportista: { ruc: string; razon_social: string } | null; vehiculo_placa: string | null; conductor: { nombre: string; licencia: string } | null; observaciones?: string[]; sustenta_salida?: boolean; catalogo_version?: string | null }
interface Motivo { codigo: string; descripcion: string; registro: boolean; salida: boolean; bloqueo: string | null; nota_salida: string | null; requiere_descripcion: boolean; proveedor: 'ESPERADO' | 'OPCIONAL' | 'NO_APLICA'; comprador: 'ESPERADO' | 'OPCIONAL' | 'NO_APLICA'; establecimientos: boolean; llegada: boolean }
interface Catalogo { version: string; norma: string; motivos: Motivo[] }
interface Historial { gre: GreExterna & { traslado: TrasladoVista | null }; documentos: Documento[]; eventos: Evento[] }
interface Habilitacion { empresa_emisora: { ruc: string; razon_social: string } | null; motivo_emisor: string | null; despacho_real_habilitable: boolean; habilitaciones: { id: number; ruc: string; modo: string; representante: string; cargo: string; responsables: number[]; vigente_hasta: string; valida: boolean; motivo: string | null }[] }
const ESTADOS: Record<string, [string, 'success' | 'neutral' | 'warning' | 'danger']> = { PENDIENTE: ['Pendiente', 'neutral'], PENDIENTE_VERIFICACION: ['Pendiente de verificación', 'warning'], VERIFICADA_MANUAL: ['Verificada manualmente', 'success'], INCIERTA: ['Incierta', 'warning'], RECHAZADA: ['Rechazada', 'danger'] };
const COTEJO: Record<string, [string, 'success' | 'neutral' | 'warning' | 'danger']> = { COINCIDE: ['Coincide', 'success'], DISCREPA: ['Discrepa', 'danger'], NO_VERIFICADO: ['No verificado', 'warning'], NO_APLICA: ['No aplica', 'neutral'] };
const DOCUMENTOS = [['6', 'RUC'], ['1', 'DNI'], ['4', 'Carnet de extranjería'], ['7', 'Pasaporte']];
const CAMPOS_NC = [['REMITENTE', 'Remitente'], ['TRANSPORTISTA', 'Transportista'], ['SERIE_NUMERO', 'Serie y número'], ['BIENES', 'Bienes']];
const ARCHIVOS_GUIA = 'application/xml,text/xml,.xml,application/pdf,image/png,image/jpeg';
const MULTIPART = { headers: { 'Content-Type': 'multipart/form-data' } };
const hoy = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Lima' }).format(new Date());
const VACIO = { ruc_emisor: '', serie: '', correlativo: '', fecha_emision: hoy(), fecha_traslado: hoy(), proyecto_id: '', producto_id: '', cantidad: '',
  motivo: '13', motivo_descripcion: '', modalidad: '02', dest_tipo: '6', dest_numero: '', dest_nombre: '', partida_ubigeo: '', partida_direccion: '', llegada_ubigeo: '', llegada_direccion: '',
  partida_est: '', llegada_est: '', prov_tipo: '6', prov_numero: '', prov_nombre: '', comp_tipo: '6', comp_numero: '', comp_nombre: '',
  peso: '', unidad_peso: 'KGM', m1l: false, transp_ruc: '', transp_nombre: '', placa: '', cond_tipo: '1', cond_numero: '', cond_nombre: '', licencia: '' };
type Form = typeof VACIO;
type EventoForm = { tipo: 'baja' | 'no-conformidad' | 'regularizacion'; g: GreExterna; motivo_codigo: string; alcance: string; campos: string[]; fecha: string; motivo: string; responsable: string; referencia: string; archivo: File | null };

function traslado(f: Form, m: Motivo | undefined) {
  const punto = (ubigeo: string, direccion: string, est: string) => ({ ubigeo, direccion: direccion.trim(), establecimiento: est || null });
  const t: Record<string, unknown> = { motivo: f.motivo, motivo_descripcion: m?.requiere_descripcion ? f.motivo_descripcion : null, modalidad: f.modalidad,
    destinatario: { tipo_documento: f.dest_tipo, documento: f.dest_numero.trim(), nombre: f.dest_nombre.trim() },
    partida: punto(f.partida_ubigeo, f.partida_direccion, f.partida_est),
    llegada: m?.llegada !== false || f.llegada_ubigeo ? punto(f.llegada_ubigeo, f.llegada_direccion, m?.llegada === false ? '' : f.llegada_est) : null,
    peso_bruto: f.peso, unidad_peso: f.unidad_peso, vehiculo_m1_l: f.m1l };
  if (m && m.proveedor !== 'NO_APLICA' && f.prov_numero.trim()) t.proveedor = { tipo_documento: f.prov_tipo, documento: f.prov_numero.trim(), nombre: f.prov_nombre.trim() };
  if (m && m.comprador !== 'NO_APLICA' && f.comp_numero.trim()) t.comprador = { tipo_documento: f.comp_tipo, documento: f.comp_numero.trim(), nombre: f.comp_nombre.trim() };
  if (f.modalidad === '01' && f.transp_ruc) t.transportista = { ruc: f.transp_ruc, razon_social: f.transp_nombre.trim() };
  if (f.modalidad === '02' && f.placa) { t.vehiculo = { placa: f.placa.toUpperCase() }; t.conductor = { tipo_documento: f.cond_tipo, documento: f.cond_numero.trim(), nombre: f.cond_nombre.trim(), licencia: f.licencia.toUpperCase() }; }
  return t;
}

export function GreExternasPage() {
  const { usuario } = useAuth();
  const [lista, setLista] = useState<GreExterna[]>([]), [proyectos, setProyectos] = useState<Proyecto[]>([]), [productos, setProductos] = useState<Producto[]>([]);
  const [loading, setLoading] = useState(true), [busy, setBusy] = useState(false), [version, setVersion] = useState(0), [error, setError] = useState(''), [aviso, setAviso] = useState('');
  const [form, setForm] = useState<Form | null>(null);
  const [verif, setVerif] = useState<{ g: GreExterna; resultado: string; observacion: string; fecha: string; propia: boolean; emisor: boolean; traslado: boolean; archivo: File | null } | null>(null);
  const [habilitacion, setHabilitacion] = useState<Habilitacion | null>(null), [detalle, setDetalle] = useState<Historial | null>(null), [evento, setEvento] = useState<EventoForm | null>(null);
  const [documento, setDocumento] = useState<DocumentoPrivado | null>(null);
  const [catalogo, setCatalogo] = useState<Catalogo | null>(null), [lugares, setLugares] = useState<Record<string, Lugar | null>>({});
  const lock = useRef(false), detalleRef = useRef<HTMLElement>(null);
  const verificador = ['ADMIN', 'CONTABILIDAD'].includes(usuario?.rol ?? ''), registra = ['ADMIN', 'ALMACEN'].includes(usuario?.rol ?? '');
  const responsable = !!habilitacion?.habilitaciones.some(h => h.valida && usuario && h.responsables.includes(usuario.id));
  useEffect(() => {
    let active = true;
    void Promise.all([api.get<GreExterna[]>('/api/gre-externas'), registra ? api.get<Proyecto[] | { items: Proyecto[] }>('/api/proyectos') : Promise.resolve(null), registra ? api.get<Producto[]>('/api/compras/catalogos/productos', { params: { limite: 100 } }) : Promise.resolve(null), api.get<Habilitacion>('/api/gre-externas/habilitacion').catch(() => null)])
      .then(([a, b, c, h]) => { if (!active) return; setLista(a.data); if (b) setProyectos(Array.isArray(b.data) ? b.data : b.data.items); if (c) setProductos(c.data); setHabilitacion(h?.data ?? null); })
      .catch(e => { if (active) setError(mensajeApi(e)); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [version, registra]);
  useEffect(() => { if (detalle) detalleRef.current?.focus(); }, [detalle]);
  useEffect(() => { if (registra && !catalogo) void api.get<Catalogo>('/api/gre-externas/catalogo').then(r => setCatalogo(r.data)).catch(e => setError(mensajeApi(e))); }, [registra, catalogo]);
  const pendientes = form ? [form.partida_ubigeo, form.llegada_ubigeo].filter(c => /^[0-9]{6}$/.test(c) && !(c in lugares)) : [];
  useEffect(() => {
    for (const c of pendientes) void api.get<Lugar>(`/api/gre-externas/catalogo/ubigeo/${c}`).then(r => setLugares(l => ({ ...l, [c]: r.data }))).catch(() => setLugares(l => ({ ...l, [c]: null })));
  }, [pendientes.join(',')]); // eslint-disable-line react-hooks/exhaustive-deps
  const motivo = catalogo?.motivos.find(m => m.codigo === form?.motivo);
  const pista = (c: string) => !/^[0-9]{6}$/.test(c) ? 'Seis dígitos, con ceros iniciales, tal como figura en la guía.' : !(c in lugares) ? 'Buscando en el directorio INEI…'
    : lugares[c] ? `${lugares[c]!.distrito}, ${lugares[c]!.provincia}, ${lugares[c]!.departamento}${lugares[c]!.observacion ? ` · ${lugares[c]!.observacion}` : ''}` : 'Este código no existe en el directorio INEI vigente.';
  const lugarTxt = (p: PuntoVista | null | undefined) => p ? `${p.ubigeo}${p.lugar ? ` (${p.lugar.distrito}, ${p.lugar.provincia}, ${p.lugar.departamento})` : ''} · ${p.direccion}${p.establecimiento ? ` · establecimiento ${p.establecimiento}` : ''}` : 'No aplica';
  async function ejecutar(accion: () => Promise<unknown>, mensaje: string) {
    if (lock.current) return false;
    lock.current = true; setBusy(true); setError(''); setAviso('');
    try { await accion(); setAviso(mensaje); setVersion(v => v + 1); return true; } catch (e) { setError(mensajeApi(e)); return false; } finally { lock.current = false; setBusy(false); }
  }
  async function verDetalle(id: number) { await ejecutar(async () => { setDetalle((await api.get<Historial>(`/api/gre-externas/${id}/historial`)).data); }, ''); }
  function subir(g: GreExterna, archivo: File) {
    const datos = new FormData(); datos.append('archivo', archivo);
    void ejecutar(async () => { await api.post(`/api/gre-externas/${g.id}/evidencia`, datos, MULTIPART); setDetalle((await api.get<Historial>(`/api/gre-externas/${g.id}/historial`)).data); }, 'Documento adjuntado. Adjuntarlo no verifica la guía: revisa el cotejo en el detalle.');
  }
  function enviarVerificacion() {
    if (!verif?.archivo) { setError('Adjunta la constancia de tu consulta en SUNAT.'); return; }
    const d = new FormData(); d.append('resultado', verif.resultado); d.append('observacion', verif.observacion); d.append('fecha_consulta', verif.fecha); d.append('consulta_propia', String(verif.propia)); d.append('emisor_contrastado', String(verif.emisor)); d.append('traslado_contrastado', String(verif.traslado)); d.append('archivo', verif.archivo);
    void ejecutar(() => api.post(`/api/gre-externas/${verif.g.id}/verificar`, d, MULTIPART), 'Resultado de la verificación registrado.').then(ok => { if (ok) setVerif(null); });
  }
  function enviarEvento() {
    if (!evento?.archivo) { setError('Adjunta el documento de respaldo del evento.'); return; }
    const d = new FormData(); d.append('motivo', evento.motivo); d.append('archivo', evento.archivo);
    if (evento.tipo === 'regularizacion') { d.append('tipo', evento.motivo_codigo); if (evento.referencia) d.append('referencia_id', evento.referencia); }
    else { d.append('fecha_evento', evento.fecha); d.append('responsable_externo', evento.responsable); }
    if (evento.tipo === 'baja') d.append('motivo_codigo', evento.motivo_codigo);
    if (evento.tipo === 'no-conformidad') { d.append('alcance', evento.alcance); d.append('campos', evento.alcance === 'PARCIAL' ? evento.campos.join(',') : ''); }
    const id = evento.g.id;
    void ejecutar(async () => { await api.post(`/api/gre-externas/${id}/${evento.tipo}`, d, MULTIPART); setDetalle((await api.get<Historial>(`/api/gre-externas/${id}/historial`)).data); }, 'Evento registrado con su documento. Kardex no comunica nada a SUNAT.').then(ok => { if (ok) setEvento(null); });
  }
  const nuevoEvento = (tipo: EventoForm['tipo'], g: GreExterna) => setEvento({ tipo, g, motivo_codigo: tipo === 'baja' ? 'ANTES_INICIO_TRASLADO' : 'DOCUMENTADA', alcance: 'PARCIAL', campos: [], fecha: hoy(), motivo: '', responsable: '', referencia: '', archivo: null });
  const columnas: ErpColumn<GreExterna>[] = [
    { key: 'numero', label: 'GRE', value: g => g.numero, render: g => <strong>{g.numero}</strong> },
    { key: 'ruc', label: 'RUC emisor', value: g => g.ruc_emisor, render: g => g.ruc_emisor },
    { key: 'traslado', label: 'Traslado', value: g => g.fecha_traslado, render: g => g.fecha_traslado },
    { key: 'estado', label: 'Estado', value: g => g.estado, render: g => <>
      <ErpStatusBadge tone={ESTADOS[g.estado]?.[1] ?? 'neutral'}>{ESTADOS[g.estado]?.[0] ?? g.estado}</ErpStatusBadge>
      {g.situacion_fiscal === 'DADA_DE_BAJA' && <ErpStatusBadge tone="danger">Dada de baja</ErpStatusBadge>}
      {g.pendiente_regularizacion && <ErpStatusBadge tone="warning">Regularización pendiente</ErpStatusBadge>}
      {g.salida_aprobada_por_id && <ErpStatusBadge tone="success">Salida aprobada</ErpStatusBadge>}
      {g.datos_traslado_completos === false && <small>Sin datos de traslado</small>}
    </> },
    { key: 'acciones', label: 'Acciones', render: g => <div className="almacenes-acciones">
      <button className="erp-button" disabled={busy} onClick={() => void verDetalle(g.id)}>Ver detalle</button>
      {g.estado === 'VERIFICADA_MANUAL' && g.salida_ensayo_disponible && !g.salida_registrada && registra && g.salida_aprobada_por_id && g.situacion_fiscal === 'VIGENTE' && <Link className="erp-button erp-button-primary" to={`/almacen/entregas?gre=${g.id}`}>Revisar salida de ensayo</Link>}
      {g.salida_registrada && <small>Salida registrada</small>}
      {registra && ['PENDIENTE', 'INCIERTA'].includes(g.estado) && g.situacion_fiscal !== 'DADA_DE_BAJA' && <label className="erp-button">Adjuntar documento<input type="file" accept={ARCHIVOS_GUIA} hidden disabled={busy} onChange={e => { const f = e.target.files?.[0]; if (f) subir(g, f); e.target.value = ''; }} /></label>}
      {registra && ['PENDIENTE', 'INCIERTA'].includes(g.estado) && g.tiene_evidencia && <button className="erp-button" disabled={busy} onClick={() => void ejecutar(() => api.post(`/api/gre-externas/${g.id}/solicitar-verificacion`), 'Verificación solicitada.')}>Solicitar verificación</button>}
      {verificador && g.estado === 'PENDIENTE_VERIFICACION' && usuario?.id !== g.registrado_por_id && <button className="erp-button erp-button-primary" disabled={busy} onClick={() => setVerif({ g, resultado: 'VALIDA', observacion: '', fecha: hoy(), propia: false, emisor: false, traslado: false, archivo: null })}>Verificar</button>}
      {verificador && g.estado === 'PENDIENTE_VERIFICACION' && usuario?.id === g.registrado_por_id && <small>La verifica otra persona</small>}
      {responsable && g.estado === 'VERIFICADA_MANUAL' && !g.salida_aprobada_por_id && g.situacion_fiscal === 'VIGENTE' && g.datos_traslado_completos && usuario?.id !== g.registrado_por_id && <button className="erp-button erp-button-primary" disabled={busy} onClick={() => void ejecutar(() => api.post(`/api/gre-externas/${g.id}/aprobar-salida`), 'Salida aprobada. La ejecuta otra persona desde Entregas.')}>Aprobar salida</button>}
    </div> },
  ];
  const t = detalle?.gre.traslado;
  const sinNc = (d: Historial) => !d.eventos.some(e => e.tipo === 'NO_CONFORMIDAD');
  return <div className="erp-page almacenes-page">
    <ErpPrivateFilePreview documento={documento} onClose={() => setDocumento(null)} />
    <ErpPageHeader level={1} title="GRE emitidas en SUNAT" module="Almacén" description="Registra las guías que emites en SUNAT SEE-SOL y su verificación por otra persona." actions={registra && <button className="erp-button erp-button-primary" disabled={busy || loading} onClick={() => setForm({ ...VACIO, ruc_emisor: habilitacion?.empresa_emisora?.ruc ?? '' })}>Registrar GRE</button>} />
    <p role="note"><strong>Verificación manual.</strong> No equivale a una CDR obtenida automáticamente y todavía no autoriza despachos: su uso comercial requiere validación del responsable tributario. Kardex no emite guías ni guarda tu Clave SOL. El cotejo de un archivo XML o PDF es una comprobación local, no una respuesta de SUNAT.</p>
    {habilitacion && <ErpFormSection title="Empresa emisora y habilitación de salidas" description={habilitacion.despacho_real_habilitable ? '' : 'Las salidas reales con GRE externa no se pueden habilitar en esta versión; solo existen habilitaciones de ensayo en instancias sintéticas.'}>
      <p>{habilitacion.empresa_emisora ? <>Empresa emisora: <strong>{habilitacion.empresa_emisora.razon_social}</strong> · RUC {habilitacion.empresa_emisora.ruc}</> : <ErpStatusBadge tone="danger">Empresa emisora no determinada: {habilitacion.motivo_emisor === 'EMISOR_AMBIGUO' ? 'varias empresas activas sin habilitación que designe una' : habilitacion.motivo_emisor}</ErpStatusBadge>}</p>
      {habilitacion.habilitaciones.length ? <ul>{habilitacion.habilitaciones.map(h => <li key={h.id}>{h.modo} · RUC {h.ruc} · {h.representante} ({h.cargo}) · hasta {h.vigente_hasta} · <ErpStatusBadge tone={h.valida ? 'success' : 'neutral'}>{h.valida ? 'Vigente' : `No vigente: ${h.motivo}`}</ErpStatusBadge></li>)}</ul> : <p>Sin habilitaciones: ninguna salida con GRE externa puede aprobarse.</p>}
    </ErpFormSection>}
    {loading && <ErpState kind="loading" title="Cargando guías…" />}
    {error && <ErpState kind="error" title="Revisa la operación" description={error} />}{aviso && <p role="status">{aviso}</p>}
    {form && <form onSubmit={e => { e.preventDefault(); void ejecutar(() => api.post('/api/gre-externas', { ruc_emisor: form.ruc_emisor, serie: form.serie, correlativo: Number(form.correlativo), fecha_emision: form.fecha_emision, fecha_traslado: form.fecha_traslado, proyecto_id: Number(form.proyecto_id), detalles: [{ producto_id: Number(form.producto_id), cantidad: form.cantidad }], traslado: traslado(form, motivo) }), 'GRE registrada. Ahora adjunta su documento.').then(ok => { if (ok) setForm(null); }); }}><ErpFormSection title="Registrar GRE emitida en SUNAT" description="Copia los datos tal como figuran en la guía emitida."><fieldset disabled={busy} className="almacenes-form">
      <ErpField label="RUC emisor" required><input required inputMode="numeric" maxLength={11} pattern="[0-9]{11}" value={form.ruc_emisor} onChange={e => setForm({ ...form, ruc_emisor: e.target.value })} /></ErpField>
      <ErpField label="Serie" required><input required minLength={4} maxLength={4} value={form.serie} onChange={e => setForm({ ...form, serie: e.target.value.toUpperCase() })} /></ErpField>
      <ErpField label="Número" required><input required inputMode="numeric" value={form.correlativo} onChange={e => setForm({ ...form, correlativo: e.target.value })} /></ErpField>
      <ErpField label="Fecha de emisión" required><input required type="date" value={form.fecha_emision} onChange={e => setForm({ ...form, fecha_emision: e.target.value })} /></ErpField>
      <ErpField label="Fecha de inicio del traslado" required><input required type="date" value={form.fecha_traslado} onChange={e => setForm({ ...form, fecha_traslado: e.target.value })} /></ErpField>
      <ErpField label="Proyecto" required><select required className="erp-select" value={form.proyecto_id} onChange={e => setForm({ ...form, proyecto_id: e.target.value })}><option value="">Elige un proyecto</option>{proyectos.map(p => <option key={p.id} value={p.id}>{p.nombre}</option>)}</select></ErpField>
      <ErpField label="Producto" required><select required className="erp-select" value={form.producto_id} onChange={e => setForm({ ...form, producto_id: e.target.value })}><option value="">Elige un producto</option>{productos.map(p => <option key={p.id} value={p.id}>{p.codigo} · {p.descripcion}</option>)}</select></ErpField>
      <ErpField label="Cantidad" required><input required inputMode="decimal" value={form.cantidad} onChange={e => setForm({ ...form, cantidad: e.target.value })} /></ErpField>
      <ErpField label="Motivo de traslado" required hint={motivo ? (motivo.bloqueo ?? motivo.nota_salida ?? (catalogo ? `Catálogo 20 de SUNAT · ${catalogo.version}` : undefined)) : 'Cargando el catálogo oficial…'}><select className="erp-select" value={form.motivo} onChange={e => setForm({ ...form, motivo: e.target.value })}>{(catalogo?.motivos ?? []).map(m => <option key={m.codigo} value={m.codigo} disabled={!m.registro}>{m.codigo} · {m.descripcion}{!m.registro ? ' (no disponible)' : !m.salida ? ' (no sustenta salida)' : ''}</option>)}</select></ErpField>
      {motivo?.requiere_descripcion && <ErpField label="Descripción del motivo" required><input required minLength={3} maxLength={100} value={form.motivo_descripcion} onChange={e => setForm({ ...form, motivo_descripcion: e.target.value })} /></ErpField>}
      <ErpField label="Tipo de documento del destinatario" required><select className="erp-select" value={form.dest_tipo} onChange={e => setForm({ ...form, dest_tipo: e.target.value })}>{DOCUMENTOS.map(([c, n]) => <option key={c} value={c}>{n}</option>)}</select></ErpField>
      <ErpField label="Documento del destinatario" required><input required maxLength={15} value={form.dest_numero} onChange={e => setForm({ ...form, dest_numero: e.target.value })} /></ErpField>
      <ErpField label="Nombre o razón social del destinatario" required><input required maxLength={250} value={form.dest_nombre} onChange={e => setForm({ ...form, dest_nombre: e.target.value })} /></ErpField>
      {(['prov', 'comp'] as const).filter(k => motivo && motivo[k === 'prov' ? 'proveedor' : 'comprador'] !== 'NO_APLICA').map(k => {
        const p = k === 'prov' ? 'proveedor' : 'comprador', esperado = motivo![p] === 'ESPERADO';
        const tipo = `${k}_tipo` as const, numero = `${k}_numero` as const, nombre = `${k}_nombre` as const;
        return <fieldset key={k}><legend>{p === 'proveedor' ? 'Proveedor' : 'Comprador'} {esperado ? '(figura en la guía para este motivo; si no lo trae, quedará observado)' : '(opcional: solo si figura en la guía)'}</legend>
          <ErpField label={`Tipo de documento del ${p}`}><select className="erp-select" value={form[tipo]} onChange={e => setForm({ ...form, [tipo]: e.target.value })}>{DOCUMENTOS.map(([c, n]) => <option key={c} value={c}>{n}</option>)}</select></ErpField>
          <ErpField label={`Documento del ${p}`}><input maxLength={15} value={form[numero]} onChange={e => setForm({ ...form, [numero]: e.target.value })} /></ErpField>
          <ErpField label={`Nombre o razón social del ${p}`} required={!!form[numero].trim()}><input required={!!form[numero].trim()} maxLength={250} value={form[nombre]} onChange={e => setForm({ ...form, [nombre]: e.target.value })} /></ErpField>
        </fieldset>;
      })}
      <ErpField label="Ubigeo de partida" required hint={pista(form.partida_ubigeo)}><input required inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={form.partida_ubigeo} onChange={e => setForm({ ...form, partida_ubigeo: e.target.value })} /></ErpField>
      <ErpField label="Dirección de partida" required><input required minLength={3} maxLength={500} value={form.partida_direccion} onChange={e => setForm({ ...form, partida_direccion: e.target.value })} /></ErpField>
      {motivo?.establecimientos && <ErpField label="Código de establecimiento de partida" required hint="Código de establecimiento anexo SUNAT (4 dígitos)."><input required inputMode="numeric" pattern="[0-9]{4}" maxLength={4} value={form.partida_est} onChange={e => setForm({ ...form, partida_est: e.target.value })} /></ErpField>}
      <ErpField label="Ubigeo de llegada" required={motivo?.llegada !== false} hint={motivo?.llegada === false && !form.llegada_ubigeo ? 'Este motivo no exige punto de llegada: déjalo vacío si la guía no lo trae.' : pista(form.llegada_ubigeo)}><input required={motivo?.llegada !== false || !!form.llegada_direccion} inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={form.llegada_ubigeo} onChange={e => setForm({ ...form, llegada_ubigeo: e.target.value })} /></ErpField>
      <ErpField label="Dirección de llegada" required={motivo?.llegada !== false}><input required={motivo?.llegada !== false || !!form.llegada_ubigeo} minLength={3} maxLength={500} value={form.llegada_direccion} onChange={e => setForm({ ...form, llegada_direccion: e.target.value })} /></ErpField>
      {motivo?.establecimientos && <ErpField label="Código de establecimiento de llegada" required hint="Código de establecimiento anexo SUNAT (4 dígitos)."><input required inputMode="numeric" pattern="[0-9]{4}" maxLength={4} value={form.llegada_est} onChange={e => setForm({ ...form, llegada_est: e.target.value })} /></ErpField>}
      <ErpField label="Peso bruto total" required><input required inputMode="decimal" value={form.peso} onChange={e => setForm({ ...form, peso: e.target.value })} /></ErpField>
      <ErpField label="Unidad de peso" required><select className="erp-select" value={form.unidad_peso} onChange={e => setForm({ ...form, unidad_peso: e.target.value })}><option value="KGM">Kilogramos</option><option value="TNE">Toneladas</option></select></ErpField>
      <ErpField label="Modalidad de traslado" required><select className="erp-select" value={form.modalidad} onChange={e => setForm({ ...form, modalidad: e.target.value })}><option value="02">02 · Transporte privado</option><option value="01">01 · Transporte público</option></select></ErpField>
      <label><input type="checkbox" checked={form.m1l} onChange={e => setForm({ ...form, m1l: e.target.checked })} /> Traslado en vehículo de categoría M1 o L (sin datos de transporte)</label>
      {form.modalidad === '01' && !form.m1l && <>
        <ErpField label="RUC del transportista" required><input required inputMode="numeric" pattern="[0-9]{11}" maxLength={11} value={form.transp_ruc} onChange={e => setForm({ ...form, transp_ruc: e.target.value })} /></ErpField>
        <ErpField label="Razón social del transportista" required><input required maxLength={250} value={form.transp_nombre} onChange={e => setForm({ ...form, transp_nombre: e.target.value })} /></ErpField>
      </>}
      {form.modalidad === '02' && !form.m1l && <>
        <ErpField label="Placa del vehículo" required><input required minLength={6} maxLength={8} value={form.placa} onChange={e => setForm({ ...form, placa: e.target.value.toUpperCase() })} /></ErpField>
        <ErpField label="Tipo de documento del conductor" required><select className="erp-select" value={form.cond_tipo} onChange={e => setForm({ ...form, cond_tipo: e.target.value })}>{DOCUMENTOS.filter(([c]) => c !== '6').map(([c, n]) => <option key={c} value={c}>{n}</option>)}</select></ErpField>
        <ErpField label="Documento del conductor" required><input required maxLength={15} value={form.cond_numero} onChange={e => setForm({ ...form, cond_numero: e.target.value })} /></ErpField>
        <ErpField label="Nombre del conductor" required><input required maxLength={250} value={form.cond_nombre} onChange={e => setForm({ ...form, cond_nombre: e.target.value })} /></ErpField>
        <ErpField label="Licencia del conductor" required><input required minLength={9} maxLength={10} value={form.licencia} onChange={e => setForm({ ...form, licencia: e.target.value.toUpperCase() })} /></ErpField>
      </>}
      <ErpFormActions><button type="submit" className="erp-button erp-button-primary">Guardar GRE</button><button type="button" className="erp-button" onClick={() => setForm(null)}>Cancelar</button></ErpFormActions>
    </fieldset></ErpFormSection></form>}
    {verif && <form onSubmit={e => { e.preventDefault(); enviarVerificacion(); }}><ErpFormSection title={`Verificar ${verif.g.numero}`}><fieldset disabled={busy} className="almacenes-form">
      <p>Consulta esta guía en SUNAT con tu propio acceso y registra lo que encontraste. Revisa también los campos que el cotejo del archivo dejó como no verificados.</p>
      <ErpField label="Resultado de la consulta" required><select className="erp-select" value={verif.resultado} onChange={e => setVerif({ ...verif, resultado: e.target.value })}><option value="VALIDA">Válida</option><option value="INCIERTA">Incierta</option><option value="NO_ENCONTRADA">No encontrada</option></select></ErpField>
      <ErpField label="Fecha de la consulta" required><input required type="date" max={hoy()} value={verif.fecha} onChange={e => setVerif({ ...verif, fecha: e.target.value })} /></ErpField>
      <ErpField label="Dónde y qué mostró SUNAT" required><input required minLength={10} maxLength={500} value={verif.observacion} onChange={e => setVerif({ ...verif, observacion: e.target.value })} /></ErpField>
      <label><input type="checkbox" checked={verif.propia} onChange={e => setVerif({ ...verif, propia: e.target.checked })} /> Yo efectué esta consulta en SUNAT</label>
      <label><input type="checkbox" checked={verif.emisor} onChange={e => setVerif({ ...verif, emisor: e.target.checked })} /> Contrasté la identidad del emisor ({verif.g.ruc_emisor})</label>
      <label><input type="checkbox" checked={verif.traslado} onChange={e => setVerif({ ...verif, traslado: e.target.checked })} /> Contrasté los datos del traslado</label>
      <ErpField label="Constancia de la consulta" required hint="No puede ser el mismo documento de la guía."><input required type="file" accept="application/pdf,image/png,image/jpeg" onChange={e => setVerif({ ...verif, archivo: e.target.files?.[0] ?? null })} /></ErpField>
      <ErpFormActions><button type="submit" className="erp-button erp-button-primary">Registrar resultado</button><button type="button" className="erp-button" onClick={() => setVerif(null)}>Cancelar</button></ErpFormActions>
    </fieldset></ErpFormSection></form>}
    {evento && <form onSubmit={e => { e.preventDefault(); enviarEvento(); }}><ErpFormSection title={`${evento.tipo === 'baja' ? 'Registrar baja efectuada en SUNAT' : evento.tipo === 'no-conformidad' ? 'Registrar no conformidad del destinatario' : 'Regularizar'} · ${evento.g.numero}`} description={evento.tipo === 'regularizacion' ? 'La regulariza una persona distinta de quien registró la baja o la no conformidad.' : 'Kardex solo registra lo ocurrido en SUNAT Operaciones en Línea: no da de baja ni comunica nada.'}><fieldset disabled={busy} className="almacenes-form">
      {evento.tipo === 'baja' && <ErpField label="Motivo de la baja" required><select className="erp-select" value={evento.motivo_codigo} onChange={e => setEvento({ ...evento, motivo_codigo: e.target.value })}><option value="ANTES_INICIO_TRASLADO">Antes del inicio del traslado</option><option value="CAMBIO_DESTINATARIO">Cambio de destinatario durante el traslado</option></select></ErpField>}
      {evento.tipo === 'no-conformidad' && <>
        <ErpField label="Alcance" required><select className="erp-select" value={evento.alcance} onChange={e => setEvento({ ...evento, alcance: e.target.value, campos: [] })}><option value="PARCIAL">Parcial</option><option value="TOTAL">Total</option></select></ErpField>
        {evento.alcance === 'PARCIAL' && <fieldset><legend>Datos objetados</legend>{CAMPOS_NC.map(([c, n]) => <label key={c}><input type="checkbox" checked={evento.campos.includes(c)} onChange={e => setEvento({ ...evento, campos: e.target.checked ? [...evento.campos, c] : evento.campos.filter(x => x !== c) })} /> {n}</label>)}</fieldset>}
      </>}
      {evento.tipo === 'regularizacion' && <>
        <ErpField label="Tipo de regularización" required><select className="erp-select" value={evento.motivo_codigo} onChange={e => setEvento({ ...evento, motivo_codigo: e.target.value, referencia: '' })}><option value="DOCUMENTADA">Tratamiento documentado</option><option value="DEVOLUCION">Devolución registrada</option><option value="NUEVA_GRE">Nueva GRE externa</option></select></ErpField>
        {evento.motivo_codigo !== 'DOCUMENTADA' && <ErpField label={evento.motivo_codigo === 'DEVOLUCION' ? 'N.° del movimiento de devolución' : 'N.° interno de la nueva GRE'} required><input required inputMode="numeric" value={evento.referencia} onChange={e => setEvento({ ...evento, referencia: e.target.value })} /></ErpField>}
      </>}
      {evento.tipo !== 'regularizacion' && <>
        <ErpField label="Fecha del evento" required><input required type="date" max={hoy()} value={evento.fecha} onChange={e => setEvento({ ...evento, fecha: e.target.value })} /></ErpField>
        <ErpField label={evento.tipo === 'baja' ? 'Quién efectuó la baja en SOL' : 'Quién comunicó la no conformidad'} required><input required minLength={3} maxLength={250} value={evento.responsable} onChange={e => setEvento({ ...evento, responsable: e.target.value })} /></ErpField>
      </>}
      <ErpField label="Detalle" required><input required minLength={10} maxLength={1000} value={evento.motivo} onChange={e => setEvento({ ...evento, motivo: e.target.value })} /></ErpField>
      <ErpField label="Documento de respaldo" required><input required type="file" accept={ARCHIVOS_GUIA} onChange={e => setEvento({ ...evento, archivo: e.target.files?.[0] ?? null })} /></ErpField>
      <ErpFormActions><button type="submit" className="erp-button erp-button-primary">Registrar</button><button type="button" className="erp-button" onClick={() => setEvento(null)}>Cancelar</button></ErpFormActions>
    </fieldset></ErpFormSection></form>}
    {detalle && <section ref={detalleRef} tabIndex={-1} aria-label={`Detalle ${detalle.gre.numero}`}>
      <ErpFormSection title={`Detalle ${detalle.gre.numero}`} description={`Situación fiscal: ${detalle.gre.situacion_fiscal === 'DADA_DE_BAJA' ? 'dada de baja' : 'vigente'}${detalle.gre.pendiente_regularizacion ? ' · regularización pendiente' : ''}`}>
        {t ? <dl className="ordenes-resumen">
          <div><dt>Motivo</dt><dd>{t.motivo}{t.motivo_nombre ? ` · ${t.motivo_nombre}` : ''}{t.motivo_descripcion ? ` · ${t.motivo_descripcion}` : ''}</dd></div><div><dt>Modalidad</dt><dd>{t.modalidad === '01' ? 'Transporte público' : 'Transporte privado'}{t.vehiculo_m1_l ? ' · vehículo M1/L' : ''}</dd></div>
          <div><dt>Destinatario</dt><dd>{t.destinatario?.nombre} · {t.destinatario?.documento}</dd></div><div><dt>Partida</dt><dd>{lugarTxt(t.partida)}</dd></div>
          {t.proveedor && <div><dt>Proveedor</dt><dd>{t.proveedor.nombre} · {t.proveedor.documento}</dd></div>}{t.comprador && <div><dt>Comprador</dt><dd>{t.comprador.nombre} · {t.comprador.documento}</dd></div>}
          <div><dt>Llegada</dt><dd>{lugarTxt(t.llegada)}</dd></div><div><dt>Peso bruto</dt><dd>{t.peso_bruto} {t.unidad_peso}</dd></div>
          {!!t.observaciones?.length && <div><dt>Observaciones</dt><dd><ul>{t.observaciones.map(o => <li key={o}>{o}</li>)}</ul></dd></div>}
          {t.transportista && <div><dt>Transportista</dt><dd>{t.transportista.razon_social} · RUC {t.transportista.ruc}</dd></div>}
          {t.conductor && <div><dt>Vehículo / conductor</dt><dd>{t.vehiculo_placa} · {t.conductor.nombre} · {t.conductor.licencia}</dd></div>}
        </dl> : <p>Esta GRE no tiene registrados los datos del traslado: no puede sustentar una salida.</p>}
        <ErpDataTable rows={detalle.documentos} rowKey={d => d.id} caption="Documentos conservados" columns={[
          { key: 'tipo', label: 'Documento', render: d => <>{d.tipo.replaceAll('_', ' ')} · {d.formato}{d.origen === 'HISTORICO' ? ' · histórico' : ''}</> },
          { key: 'cotejo', label: 'Cotejo local (no oficial)', render: d => d.cotejo ? <><ErpStatusBadge tone={COTEJO[d.cotejo.resultado]?.[1] ?? 'neutral'}>{COTEJO[d.cotejo.resultado]?.[0] ?? d.cotejo.resultado}</ErpStatusBadge>{d.cotejo.discrepancias.length > 0 && <small> Discrepa: {d.cotejo.discrepancias.join(', ')}</small>}{d.cotejo.no_verificados.length > 0 && <small> No verificado: {d.cotejo.no_verificados.length} campos</small>}</> : '—' },
          { key: 'hash', label: 'SHA-256', render: d => <small>{d.sha256.slice(0, 16)}…</small> },
          { key: 'fecha', label: 'Fecha', render: d => new Date(d.creado_en).toLocaleString('es-PE') },
          // UAT-002: existing tenant/permission-checked endpoint. PDF/images open in the shared viewer; XML is never rendered, only downloaded.
          { key: 'archivo', label: 'Archivo', render: d => {
            const nombre = `GRE-${detalle.gre.numero}-${d.tipo.toLowerCase()}${d.formato === 'PDF' ? '.pdf' : d.formato === 'XML' ? '.xml' : ''}`;
            const cargar = () => obtenerArchivoApi(`/api/gre-externas/${detalle.gre.id}/documentos/${d.id}`);
            return d.formato === 'XML'
              ? <button type="button" className="erp-button" disabled={busy} onClick={() => void ejecutar(() => descargarArchivoVerificado(cargar, nombre), '')}>Descargar XML</button>
              : <button type="button" className="erp-button" onClick={() => setDocumento({ nombre, cargar })}>Ver archivo</button>;
          } },
        ]} />
        {detalle.eventos.length > 0 && <ErpDataTable rows={detalle.eventos} rowKey={e => e.id} caption="Eventos fiscales registrados" columns={[
          { key: 'tipo', label: 'Evento', render: e => <>{e.tipo.replaceAll('_', ' ')} · {e.motivo_codigo.replaceAll('_', ' ')}{e.campos?.length ? ` (${e.campos.join(', ')})` : ''}</> },
          { key: 'fecha', label: 'Fecha', render: e => e.fecha_evento }, { key: 'stock', label: 'Situación del stock', render: e => e.situacion_stock.replaceAll('_', ' ') },
          { key: 'detalle', label: 'Detalle', render: e => <>{e.motivo}<small> · {e.responsable_externo}</small></> },
        ]} />}
        <div className="almacenes-acciones">
          {registra && detalle.gre.situacion_fiscal === 'VIGENTE' && <button className="erp-button" disabled={busy} onClick={() => nuevoEvento('baja', detalle.gre)}>Registrar baja</button>}
          {registra && sinNc(detalle) && <button className="erp-button" disabled={busy} onClick={() => nuevoEvento('no-conformidad', detalle.gre)}>Registrar no conformidad</button>}
          {verificador && detalle.gre.pendiente_regularizacion && <button className="erp-button erp-button-primary" disabled={busy} onClick={() => nuevoEvento('regularizacion', detalle.gre)}>Regularizar</button>}
          <button className="erp-button" onClick={() => setDetalle(null)}>Cerrar detalle</button>
        </div>
      </ErpFormSection>
    </section>}
    {!loading && <ErpDataTable rows={lista} columns={columnas} rowKey={g => g.id} caption="GRE emitidas en SUNAT" />}
  </div>;
}
