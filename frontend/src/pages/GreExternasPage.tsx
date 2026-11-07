import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, mensajeApi } from '../api/client';
import { ErpField, ErpFormActions, ErpFormSection } from '../components/erp/ErpForm';
import { ErpPageHeader, ErpState, ErpStatusBadge } from '../components/erp/ErpFeedback';
import { useAuth } from '../auth/AuthContext';
import { ErpDataTable } from '../components/erp/ErpDataTable';
import type { ErpColumn } from '../components/erp/ErpDataTable';
import './MaestrosAlmacenesPage.css';

interface GreExterna { salida_registrada?: boolean; salida_ensayo_disponible?: boolean; id: number; numero: string; ruc_emisor: string; proyecto_id: number; fecha_emision: string; fecha_traslado: string; estado: string; tiene_evidencia: boolean; consulta_resultado: string | null; consulta_observacion: string | null; registrado_por_id: number; verificado_por_id: number | null }
interface Proyecto { id: number; nombre: string }
interface Producto { id: number; codigo: string; descripcion: string }
const ESTADOS: Record<string, [string, 'success' | 'neutral' | 'warning' | 'danger']> = { PENDIENTE: ['Pendiente', 'neutral'], PENDIENTE_VERIFICACION: ['Pendiente de verificación', 'warning'], VERIFICADA_MANUAL: ['Verificada manualmente', 'success'], INCIERTA: ['Incierta', 'warning'], RECHAZADA: ['Rechazada', 'danger'] };
const hoy = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Lima' }).format(new Date());
const VACIO = { ruc_emisor: '', serie: '', correlativo: '', fecha_emision: hoy(), fecha_traslado: hoy(), proyecto_id: '', producto_id: '', cantidad: '' };

export function GreExternasPage() {
  const { usuario } = useAuth();
  const [lista, setLista] = useState<GreExterna[]>([]), [proyectos, setProyectos] = useState<Proyecto[]>([]), [productos, setProductos] = useState<Producto[]>([]);
  const [loading, setLoading] = useState(true), [busy, setBusy] = useState(false), [version, setVersion] = useState(0), [error, setError] = useState(''), [aviso, setAviso] = useState('');
  const [form, setForm] = useState<typeof VACIO | null>(null);
  const [verif, setVerif] = useState<{ g: GreExterna; resultado: string; observacion: string; fecha: string; propia: boolean; emisor: boolean; traslado: boolean; archivo: File | null } | null>(null);
  const lock = useRef(false);
  const verificador = ['ADMIN', 'CONTABILIDAD'].includes(usuario?.rol ?? ''), registra = ['ADMIN', 'ALMACEN'].includes(usuario?.rol ?? '');
  useEffect(() => {
    let active = true;
    void Promise.all([api.get<GreExterna[]>('/api/gre-externas'), registra ? api.get<Proyecto[] | { items: Proyecto[] }>('/api/proyectos') : Promise.resolve(null), registra ? api.get<Producto[]>('/api/compras/catalogos/productos', { params: { limite: 100 } }) : Promise.resolve(null)])
      .then(([a, b, c]) => { if (!active) return; setLista(a.data); if (b) setProyectos(Array.isArray(b.data) ? b.data : b.data.items); if (c) setProductos(c.data); })
      .catch(e => { if (active) setError(mensajeApi(e)); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [version, registra]);
  async function ejecutar(accion: () => Promise<unknown>, mensaje: string) {
    if (lock.current) return false;
    lock.current = true; setBusy(true); setError(''); setAviso('');
    try { await accion(); setAviso(mensaje); setVersion(v => v + 1); return true; } catch (e) { setError(mensajeApi(e)); return false; } finally { lock.current = false; setBusy(false); }
  }
  function subir(g: GreExterna, archivo: File) {
    const datos = new FormData(); datos.append('archivo', archivo);
    void ejecutar(() => api.post(`/api/gre-externas/${g.id}/evidencia`, datos, { headers: { 'Content-Type': 'multipart/form-data' } }), 'Documento adjuntado. Adjuntarlo no verifica la guía.');
  }
  function enviarVerificacion() {
    if (!verif?.archivo) { setError('Adjunta la constancia de tu consulta en SUNAT.'); return; }
    const d = new FormData(); d.append('resultado', verif.resultado); d.append('observacion', verif.observacion); d.append('fecha_consulta', verif.fecha); d.append('consulta_propia', String(verif.propia)); d.append('emisor_contrastado', String(verif.emisor)); d.append('traslado_contrastado', String(verif.traslado)); d.append('archivo', verif.archivo);
    void ejecutar(() => api.post(`/api/gre-externas/${verif.g.id}/verificar`, d, { headers: { 'Content-Type': 'multipart/form-data' } }), 'Resultado de la verificación registrado.').then(ok => { if (ok) setVerif(null); });
  }
  const columnas: ErpColumn<GreExterna>[] = [
    { key: 'numero', label: 'GRE', value: g => g.numero, render: g => <strong>{g.numero}</strong> },
    { key: 'ruc', label: 'RUC emisor', value: g => g.ruc_emisor, render: g => g.ruc_emisor },
    { key: 'traslado', label: 'Traslado', value: g => g.fecha_traslado, render: g => g.fecha_traslado },
    { key: 'estado', label: 'Estado', value: g => g.estado, render: g => <ErpStatusBadge tone={ESTADOS[g.estado]?.[1] ?? 'neutral'}>{ESTADOS[g.estado]?.[0] ?? g.estado}</ErpStatusBadge> },
    { key: 'acciones', label: 'Acciones', render: g => <div className="almacenes-acciones">
      {g.estado === 'VERIFICADA_MANUAL' && g.salida_ensayo_disponible && !g.salida_registrada && registra && <Link className="erp-button erp-button-primary" to={`/almacen/entregas?gre=${g.id}`}>Revisar salida de ensayo</Link>}
      {g.salida_registrada && <small>Salida registrada</small>}
      {registra && ['PENDIENTE', 'INCIERTA'].includes(g.estado) && <label className="erp-button">Adjuntar documento<input type="file" accept="application/pdf,image/png,image/jpeg" hidden disabled={busy} onChange={e => { const f = e.target.files?.[0]; if (f) subir(g, f); e.target.value = ''; }} /></label>}
      {registra && ['PENDIENTE', 'INCIERTA'].includes(g.estado) && g.tiene_evidencia && <button className="erp-button" disabled={busy} onClick={() => void ejecutar(() => api.post(`/api/gre-externas/${g.id}/solicitar-verificacion`), 'Verificación solicitada.')}>Solicitar verificación</button>}
      {verificador && g.estado === 'PENDIENTE_VERIFICACION' && usuario?.id !== g.registrado_por_id && <button className="erp-button erp-button-primary" disabled={busy} onClick={() => setVerif({ g, resultado: 'VALIDA', observacion: '', fecha: hoy(), propia: false, emisor: false, traslado: false, archivo: null })}>Verificar</button>}
      {verificador && g.estado === 'PENDIENTE_VERIFICACION' && usuario?.id === g.registrado_por_id && <small>La verifica otra persona</small>}
    </div> },
  ];
  return <div className="erp-page almacenes-page">
    <ErpPageHeader level={1} title="GRE emitidas en SUNAT" module="Almacén" description="Registra las guías que emites en SUNAT SEE-SOL y su verificación por otra persona." actions={registra && <button className="erp-button erp-button-primary" disabled={busy || loading} onClick={() => setForm({ ...VACIO })}>Registrar GRE</button>} />
    <p role="note"><strong>Verificación manual.</strong> No equivale a una CDR obtenida automáticamente y todavía no autoriza despachos: su uso comercial requiere validación del responsable tributario. Kardex no emite guías ni guarda tu Clave SOL.</p>
    {loading && <ErpState kind="loading" title="Cargando guías…" />}
    {error && <ErpState kind="error" title="Revisa la operación" description={error} />}{aviso && <p role="status">{aviso}</p>}
    {form && <form onSubmit={e => { e.preventDefault(); void ejecutar(() => api.post('/api/gre-externas', { ruc_emisor: form.ruc_emisor, serie: form.serie, correlativo: Number(form.correlativo), fecha_emision: form.fecha_emision, fecha_traslado: form.fecha_traslado, proyecto_id: Number(form.proyecto_id), detalles: [{ producto_id: Number(form.producto_id), cantidad: form.cantidad }] }), 'GRE registrada. Ahora adjunta su documento.').then(ok => { if (ok) setForm(null); }); }}><ErpFormSection title="Registrar GRE emitida en SUNAT"><fieldset disabled={busy} className="almacenes-form">
      <ErpField label="RUC emisor" required><input required inputMode="numeric" maxLength={11} pattern="[0-9]{11}" value={form.ruc_emisor} onChange={e => setForm({ ...form, ruc_emisor: e.target.value })} /></ErpField>
      <ErpField label="Serie" required><input required minLength={4} maxLength={4} value={form.serie} onChange={e => setForm({ ...form, serie: e.target.value.toUpperCase() })} /></ErpField>
      <ErpField label="Número" required><input required inputMode="numeric" value={form.correlativo} onChange={e => setForm({ ...form, correlativo: e.target.value })} /></ErpField>
      <ErpField label="Fecha de emisión" required><input required type="date" value={form.fecha_emision} onChange={e => setForm({ ...form, fecha_emision: e.target.value })} /></ErpField>
      <ErpField label="Fecha de inicio del traslado" required><input required type="date" value={form.fecha_traslado} onChange={e => setForm({ ...form, fecha_traslado: e.target.value })} /></ErpField>
      <ErpField label="Proyecto" required><select required className="erp-select" value={form.proyecto_id} onChange={e => setForm({ ...form, proyecto_id: e.target.value })}><option value="">Elige un proyecto</option>{proyectos.map(p => <option key={p.id} value={p.id}>{p.nombre}</option>)}</select></ErpField>
      <ErpField label="Producto" required><select required className="erp-select" value={form.producto_id} onChange={e => setForm({ ...form, producto_id: e.target.value })}><option value="">Elige un producto</option>{productos.map(p => <option key={p.id} value={p.id}>{p.codigo} · {p.descripcion}</option>)}</select></ErpField>
      <ErpField label="Cantidad" required><input required inputMode="decimal" value={form.cantidad} onChange={e => setForm({ ...form, cantidad: e.target.value })} /></ErpField>
      <ErpFormActions><button type="submit" className="erp-button erp-button-primary">Guardar GRE</button><button type="button" className="erp-button" onClick={() => setForm(null)}>Cancelar</button></ErpFormActions>
    </fieldset></ErpFormSection></form>}
    {verif && <form onSubmit={e => { e.preventDefault(); enviarVerificacion(); }}><ErpFormSection title={`Verificar ${verif.g.numero}`}><fieldset disabled={busy} className="almacenes-form">
      <p>Consulta esta guía en SUNAT con tu propio acceso y registra lo que encontraste.</p>
      <ErpField label="Resultado de la consulta" required><select className="erp-select" value={verif.resultado} onChange={e => setVerif({ ...verif, resultado: e.target.value })}><option value="VALIDA">Válida</option><option value="INCIERTA">Incierta</option><option value="NO_ENCONTRADA">No encontrada</option></select></ErpField>
      <ErpField label="Fecha de la consulta" required><input required type="date" max={hoy()} value={verif.fecha} onChange={e => setVerif({ ...verif, fecha: e.target.value })} /></ErpField>
      <ErpField label="Dónde y qué mostró SUNAT" required><input required minLength={10} maxLength={500} value={verif.observacion} onChange={e => setVerif({ ...verif, observacion: e.target.value })} /></ErpField>
      <label><input type="checkbox" checked={verif.propia} onChange={e => setVerif({ ...verif, propia: e.target.checked })} /> Yo efectué esta consulta en SUNAT</label>
      <label><input type="checkbox" checked={verif.emisor} onChange={e => setVerif({ ...verif, emisor: e.target.checked })} /> Contrasté la identidad del emisor ({verif.g.ruc_emisor})</label>
      <label><input type="checkbox" checked={verif.traslado} onChange={e => setVerif({ ...verif, traslado: e.target.checked })} /> Contrasté los datos del traslado</label>
      <ErpField label="Constancia de la consulta" required hint="No puede ser el mismo documento de la guía."><input required type="file" accept="application/pdf,image/png,image/jpeg" onChange={e => setVerif({ ...verif, archivo: e.target.files?.[0] ?? null })} /></ErpField>
      <ErpFormActions><button type="submit" className="erp-button erp-button-primary">Registrar resultado</button><button type="button" className="erp-button" onClick={() => setVerif(null)}>Cancelar</button></ErpFormActions>
    </fieldset></ErpFormSection></form>}
    {!loading && <ErpDataTable rows={lista} columns={columnas} rowKey={g => g.id} caption="GRE emitidas en SUNAT" />}
  </div>;
}
