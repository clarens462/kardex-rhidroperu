import { useEffect, useMemo, useRef, useState } from 'react';
import type { RefObject } from 'react';
import { Link } from 'react-router-dom';
import { cancelarGuia, capacidadesGre, catalogosGre, prepararGuia, reservarCorrelativo, seriesGre, transporteGre, validarGuia } from '../api/gre';
import type { CatalogosGre, Conductor, DestinoGre, GuiaGre, SerieGre, Vehiculo } from '../api/gre';
import { listarAlmacenes } from '../api/almacenes';
import type { Almacen } from '../api/almacenes';
import { mensajeApi } from '../api/client';
import { textoUbicacion } from '../api/ubigeo';
import type { Proyecto } from '../types/proyecto';
import { UbigeoSelector } from './UbigeoSelector';
import { GreEnvioPanel } from './GreEnvioPanel';

type Materiales = { fecha: string; observacion: string | null; detalles: { producto_id: number; cantidad: number }[] };
const hoy = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const nuevaClave = () => (globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}`);
const DESTINOS: [DestinoGre, string][] = [['PROYECTO', 'Proyecto'], ['ALMACEN', 'Otro almacén de la empresa'], ['TERCERO', 'Cliente o tercero']];

/** Lo que la página de Entregas necesita para su pie: el siguiente paso de la GRE y el aviso si falló. */
export interface EstadoGreEntrega {
  faltantes: string[]; conEntrega: boolean;
  pie?: { texto: string; deshabilitado: boolean } | null;
  falloPosterior?: { paso: 'reserva' | 'envio'; detalle: string; numero: string | null } | null;
}

/** GRE dentro de Nueva entrega: mismos materiales, direcciones de los maestros. No transmite nada a SUNAT. */
export function GreEntregaSection({ activa, onActivaChange, proyectoId, proyectos, construirMateriales, disabled, accion, accionPie, movimientoId = null, entregaRevisada = false, onEstado }: {
  activa: boolean; onActivaChange: (v: boolean) => void; proyectoId: string; proyectos: Proyecto[];
  construirMateriales: () => Materiales | null; disabled?: boolean;
  /** La entrega llama aquí antes de registrar la salida: prepara y valida la guía, sin mover stock. */
  accion?: RefObject<(() => Promise<GuiaGre | null>) | null>;
  accionPie?: RefObject<(() => void) | null>;
  movimientoId?: number | null; entregaRevisada?: boolean;
  onEstado?: (estado: EstadoGreEntrega) => void;
}) {
  const [puede, setPuede] = useState(false);
  const [cat, setCat] = useState<CatalogosGre>(), [vehiculos, setVehiculos] = useState<Vehiculo[]>([]), [conductores, setConductores] = useState<Conductor[]>([]);
  const [almacenes, setAlmacenes] = useState<Almacen[] | null>(null), [series, setSeries] = useState<SerieGre[]>([]);
  const [destino, setDestino] = useState<DestinoGre>('PROYECTO'), [almacenId, setAlmacenId] = useState(''), [imputar, setImputar] = useState(true);
  const [tercero, setTercero] = useState({ tipo_documento: '6', numero_documento: '', razon_social: '', direccion: '', ubigeo: null as string | null });
  const [motivo, setMotivo] = useState('13'), [descripcion, setDescripcion] = useState('Traslado de materiales a obra');
  const [modalidad, setModalidad] = useState('02'), [vehiculoId, setVehiculoId] = useState(''), [conductorId, setConductorId] = useState('');
  const [transportista, setTransportista] = useState({ ruc: '', razon_social: '' });
  const [fechaTraslado, setFechaTraslado] = useState(hoy()), [peso, setPeso] = useState(''), [unidad, setUnidad] = useState('KGM');
  const [guia, setGuia] = useState<GuiaGre | null>(null), [serieId, setSerieId] = useState(''), [error, setError] = useState(''), [busy, setBusy] = useState(false);
  const [envio, setEnvio] = useState({ preparado: false, error: '', busy: false, simulado: false, revision: false }), [autoEnvio, setAutoEnvio] = useState(false);
  const accionEnvio = useRef<(() => void) | null>(null);
  const clave = useRef(nuevaClave());
  // shortcut: si la consulta de capacidades falla se oculta la opción; la entrega sigue disponible y el servidor sigue siendo la autoridad.
  useEffect(() => { let active = true; void capacidadesGre().then(c => { if (active) setPuede(c['gre.preparar']); }).catch(() => { if (active) setPuede(false); }); return () => { active = false; }; }, []);
  useEffect(() => {
    if (!activa || cat) return;
    let active = true;
    void Promise.all([catalogosGre(), transporteGre(), seriesGre()]).then(([c, t, s]) => { if (!active) return; setCat(c); const activos = t.vehiculos.filter(v => v.activo); setVehiculos(activos); if (activos.length === 1) setVehiculoId(String(activos[0].id)); setConductores(t.conductores.filter(x => x.activo)); setSeries(s); })
      .catch(e => { if (active) setError(mensajeApi(e)); });
    void listarAlmacenes().then(a => { if (active) setAlmacenes(a.filter(x => x.activo && x.rol_efectivo !== 'PRINCIPAL')); }).catch(() => { if (active) setAlmacenes(null); });
    return () => { active = false; };
  }, [activa, cat]);
  const proyecto = proyectos.find(p => String(p.id) === proyectoId);
  const vehiculo = vehiculos.find(v => String(v.id) === vehiculoId);
  const habitual = conductores.find(c => c.id === vehiculo?.conductor_habitual_id);
  const motivos = useMemo(() => cat?.motivos.filter(m => m.destinos.includes(destino)) ?? [], [cat, destino]);
  const requiereDescripcion = motivos.find(m => m.codigo === motivo)?.requiere_descripcion;
  const cambiarDestino = (d: DestinoGre) => { setDestino(d); const m = cat?.motivo_propuesto[d] ?? '13'; setMotivo(m); setDescripcion(m === '13' ? 'Traslado de materiales a obra' : ''); setGuia(null); };
  const empresaId = proyecto?.empresa_id ?? null;
  const conEntrega = destino !== 'ALMACEN';
  const faltantes = [
    ...(destino !== 'ALMACEN' && !proyecto ? ['proyecto'] : []),
    ...(proyecto && !empresaId ? ['empresa responsable del proyecto (Maestros → Proyectos)'] : []),
    ...(destino === 'ALMACEN' && !almacenId ? ['almacén receptor'] : []),
    ...(destino === 'TERCERO' && !imputar ? ['proyecto al que se imputa el material'] : []),
    ...(destino === 'TERCERO' && !(tercero.numero_documento && tercero.razon_social.trim() && tercero.direccion.trim() && tercero.ubigeo) ? ['datos del destinatario'] : []),
    ...(requiereDescripcion && !descripcion.trim() ? ['descripción del motivo'] : []),
    ...(modalidad === '02' && !vehiculoId ? ['vehículo'] : []),
    ...(modalidad === '01' && !(transportista.ruc.length === 11 && transportista.razon_social.trim()) ? ['RUC y razón social del transportista'] : []),
    ...(!(Number(peso) > 0) ? ['peso bruto'] : []),
  ];
  const faltantesClave = faltantes.join('|');
  const seriesEmpresa = series.filter(s => s.empresa_id === empresaId);
  const serieElegida = serieId || (seriesEmpresa.length === 1 ? String(seriesEmpresa[0].id) : '');
  // Tras registrar la salida, el siguiente paso de la guía es la acción principal del pie.
  const posterior = !!movimientoId && !!guia;
  const pieTexto = !posterior ? null : guia.estado === 'BORRADOR' ? 'Validar datos de preparación' : guia.estado === 'VALIDADA' ? (error ? 'Reintentar reservar número' : 'Reservar número y preparar envío')
    : guia.estado === 'CORRELATIVO_RESERVADO' && !envio.preparado ? (envio.error ? 'Reintentar preparar envío' : 'Preparar envío') : null;
  const pieDeshabilitado = busy || envio.busy || disabled || (guia?.estado === 'VALIDADA' && !serieElegida);
  const falloPaso = posterior && guia?.estado === 'VALIDADA' && error ? 'reserva' : posterior && envio.error ? 'envio' : null;
  const falloDetalle = falloPaso === 'reserva' ? error : envio.error;
  const numeroGuia = guia?.numero ?? null;
  useEffect(() => {
    onEstado?.({ faltantes: faltantesClave ? faltantesClave.split('|') : [], conEntrega, pie: pieTexto ? { texto: pieTexto, deshabilitado: !!pieDeshabilitado } : null, falloPosterior: falloPaso ? { paso: falloPaso, detalle: falloDetalle, numero: numeroGuia } : null });
  }, [faltantesClave, conEntrega, onEstado, pieTexto, pieDeshabilitado, falloPaso, falloDetalle, numeroGuia]);
  // Si cambian los materiales tras preparar y aún no hay salida, esa guía ya no los representa.
  useEffect(() => {
    if (entregaRevisada || !conEntrega || movimientoId || !guia) return;
    void Promise.resolve().then(() => { setGuia(null); clave.current = nuevaClave(); });
  }, [entregaRevisada, conEntrega, movimientoId, guia]);
  useEffect(() => { if (accion) accion.current = preparar; });
  useEffect(() => { if (accionPie) accionPie.current = siguientePaso; });

  async function preparar(): Promise<GuiaGre | null> {
    setError('');
    const materiales = construirMateriales();
    if (!materiales) return null;
    if (destino !== 'ALMACEN' && (!proyecto || (destino === 'TERCERO' && !imputar))) { setError(destino === 'PROYECTO' ? 'Selecciona el proyecto de destino arriba.' : 'Selecciona arriba el proyecto al que se imputa el material.'); return null; }
    if (!empresaId) { setError('El proyecto seleccionado no tiene empresa responsable; complétala en Maestros → Proyectos.'); return null; }
    if (!(Number(peso) > 0)) { setError('Indica el peso bruto total del traslado.'); return null; }
    setBusy(true);
    try {
      const preparada = guia ?? await prepararGuia({
        clave_idempotencia: clave.current, empresa_id: empresaId, destino_tipo: destino,
        destino_almacen_id: destino === 'ALMACEN' ? Number(almacenId) || null : null,
        entrega: { ...materiales, proyecto_id: destino === 'ALMACEN' ? null : Number(proyectoId) },
        tercero: destino === 'TERCERO' ? { ...tercero, direccion: tercero.direccion.trim() } : null,
        motivo, descripcion_motivo: requiereDescripcion ? descripcion.trim() || null : null, modalidad,
        vehiculo_id: modalidad === '02' ? Number(vehiculoId) || null : null, conductor_id: modalidad === '02' && conductorId ? Number(conductorId) : null,
        transportista: modalidad === '01' ? { ruc: transportista.ruc.trim(), razon_social: transportista.razon_social.trim() } : null,
        fecha_inicio_traslado: fechaTraslado, peso_bruto: Number(peso).toFixed(3), unidad_peso: unidad,
      });
      setGuia(preparada);
      const validada = preparada.estado === 'BORRADOR' ? await validarGuia(preparada.id) : preparada;
      setGuia(validada);
      return validada;
    } catch (e) { setError(mensajeApi(e)); return null; } finally { setBusy(false); }
  }
  async function paso(fn: () => Promise<GuiaGre>) { setError(''); setBusy(true); try { const g = await fn(); setGuia(g); return g; } catch (e) { setError(mensajeApi(e)); return null; } finally { setBusy(false); } }
  function siguientePaso() {
    if (!guia) return;
    if (guia.estado === 'BORRADOR') void paso(() => validarGuia(guia.id));
    else if (guia.estado === 'VALIDADA') void paso(() => reservarCorrelativo(guia.id, Number(serieElegida))).then(g => { if (g?.estado === 'CORRELATIVO_RESERVADO') setAutoEnvio(true); });
    else accionEnvio.current?.();
  }
  const punto = (p: GuiaGre['partida']) => `${p.direccion} — ${textoUbicacion(p.ubicacion)}${p.codigo_establecimiento ? ` · Establecimiento ${p.codigo_establecimiento}` : ''}`;
  const unidadPeso = unidad === 'KGM' ? 'kg' : unidad;

  if (!puede || (movimientoId && !activa)) return null;

  if (posterior) {
    const reservado = guia.estado === 'CORRELATIVO_RESERVADO';
    const estadoGre = envio.revision ? <span className="st sa2">En revisión {guia.numero}: conciliar antes de cancelar</span> : envio.preparado && envio.simulado ? <span className="st si">Simulada {guia.numero}: documento de prueba</span> : envio.preparado ? <span className="st si">Envío preparado {guia.numero}, sin transmitir</span> : reservado ? <span className="st sa2">Número {guia.numero} reservado, envío pendiente</span> : <span className="st si">Preparada, validada localmente</span>;
    return <section className="gre-panel" aria-label="Documentos de este traslado">
      <div className="sc"><h3>Documentos de este traslado</h3>
        <dl className="dl"><dt>Entrega</dt><dd><span className="st so">Registrada</span></dd><dt>GRE</dt><dd>{estadoGre}</dd><dt>Ante SUNAT</dt><dd><span className="st sn">{envio.simulado ? 'No enviada: sin validez tributaria' : 'No emitida'}</span></dd></dl>
        <p style={{ color: 'var(--txt2)', marginTop: 8 }}>Este entorno no envía nada a SUNAT.</p></div>
      {guia.estado === 'VALIDADA' && <div className="sc"><div className="f"><label htmlFor="gre-serie">Serie GRE</label><select id="gre-serie" className="in" value={serieElegida} onChange={e => setSerieId(e.target.value)}><option value="">Selecciona…</option>{seriesEmpresa.map(s => <option key={s.id} value={s.id}>{s.serie}</option>)}</select></div></div>}
      {reservado && <div className="sc"><GreEnvioPanel guiaId={guia.id} numero={guia.numero} auto={autoEnvio} accion={accionEnvio} onCambio={setEnvio} /></div>}
      <div className="sc"><details className="fif"><summary>Datos de la GRE {guia.numero ?? '(sin correlativo)'}</summary>
        <dl className="dl" style={{ marginTop: 8 }}><dt>Estado</dt><dd>{guia.estado.replaceAll('_', ' ')}</dd><dt>Partida</dt><dd>{punto(guia.partida)}</dd><dt>Llegada</dt><dd>{punto(guia.llegada)}{guia.llegada.heredada_de ? ' · heredada del proyecto principal' : ''}</dd>
          <dt>Destinatario</dt><dd>{guia.destinatario.nombre}{guia.destinatario.numero_documento ? ` · ${guia.destinatario.numero_documento}` : ''}</dd>
          <dt>Transporte</dt><dd>{guia.transporte.vehiculo ? `${guia.transporte.vehiculo.placa} · ${guia.transporte.conductor?.nombres} ${guia.transporte.conductor?.apellidos}` : `${guia.transporte.transportista?.razon_social} · RUC ${guia.transporte.transportista?.ruc}`}</dd>
          <dt>Motivo</dt><dd>{cat?.motivos.find(m => m.codigo === guia.motivo)?.nombre ?? guia.motivo}{guia.descripcion_motivo ? ` · ${guia.descripcion_motivo}` : ''}</dd>
          <dt>Inicio del traslado</dt><dd>{guia.fecha_inicio_traslado ?? '—'}</dd>
          <dt>Peso bruto</dt><dd>{guia.peso_bruto != null ? `${guia.peso_bruto} ${guia.unidad_peso ?? ''}` : '—'}</dd>
          <dt>Bienes</dt><dd>{guia.entrega?.detalles.length ? `${guia.entrega.detalles.length} ${guia.entrega.detalles.length === 1 ? 'línea' : 'líneas'} de la entrega` : '—'}</dd></dl>
        {guia.bloqueos_emision.length > 0 && <div style={{ marginTop: 8 }}><strong>Antes de emitir:</strong><ul>{guia.bloqueos_emision.map(b => <li key={b}>{b}</li>)}</ul></div>}
      </details></div>
    </section>;
  }

  const bloqueado = busy || !!disabled || !!guia;
  return <section className="sc gre-panel" aria-label="Guía de remisión electrónica">
    <label style={{ display: 'flex', gap: 12, alignItems: 'flex-start', cursor: 'pointer' }}><input type="checkbox" style={{ width: 20, height: 20, margin: '1px 0 0', flex: 'none' }} checked={activa} disabled={disabled} onChange={e => { onActivaChange(e.target.checked); setGuia(null); clave.current = nuevaClave(); }} />
      <span><strong style={{ fontWeight: 600 }}>Preparar GRE</strong><br /><span style={{ color: 'var(--txt2)' }}>Guía de remisión electrónica para el traslado. No se envía a SUNAT.</span></span></label>
    {activa && <div className="stk" style={{ marginTop: 12 }}>
      {error && <p role="alert" className="fe">{error}</p>}
      {guia && conEntrega && <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}><span className="st so">GRE preparada; se reutiliza</span><button type="button" className="btn bte" disabled={busy || disabled} onClick={() => void paso(() => cancelarGuia(guia.id, 'Cancelada antes del despacho')).then(g => { if (g) { setGuia(null); clave.current = nuevaClave(); } })}>Cancelar esta GRE</button></div>}
      {!cat ? <p role="status" style={{ color: 'var(--txt2)' }}>Cargando datos de la GRE…</p> : <>
        <div className="dos">
          <div className="f"><label htmlFor="gre-destino">Destino <i>*</i></label><select id="gre-destino" className="in" disabled={bloqueado} value={destino} onChange={e => cambiarDestino(e.target.value as DestinoGre)}>{DESTINOS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></div>
          <div className="f"><label htmlFor="gre-modalidad">Transporte <i>*</i></label><select id="gre-modalidad" className="in" disabled={bloqueado} value={modalidad} onChange={e => setModalidad(e.target.value)}>{cat.modalidades.map(m => <option key={m.codigo} value={m.codigo}>{m.nombre}</option>)}</select></div>
        </div>
        {destino === 'ALMACEN' && (almacenes === null ? <p style={{ color: 'var(--txt2)' }}>No tienes acceso al maestro de almacenes.</p> :
          <div className="f"><label htmlFor="gre-almacen">Almacén receptor <i>*</i></label><select id="gre-almacen" className="in" disabled={bloqueado} value={almacenId} onChange={e => setAlmacenId(e.target.value)}><option value="">Selecciona…</option>{almacenes.map(a => <option key={a.id} value={a.id}>{a.codigo} · {a.nombre}{a.ubicacion ? '' : ' (sin ubicación)'}</option>)}</select></div>)}
        {destino === 'TERCERO' && <>
          <label style={{ display: 'flex', gap: 8, alignItems: 'center' }}><input type="checkbox" disabled={bloqueado} checked={imputar} onChange={e => setImputar(e.target.checked)} />Imputar el material al proyecto seleccionado</label>
          <div className="dos">
            <div className="f"><label htmlFor="gre-t-doc">Tipo de documento <i>*</i></label><select id="gre-t-doc" className="in" disabled={bloqueado} value={tercero.tipo_documento} onChange={e => setTercero({ ...tercero, tipo_documento: e.target.value })}>{cat.documentos.map(d => <option key={d.codigo} value={d.codigo}>{d.nombre}</option>)}</select></div>
            <div className="f"><label htmlFor="gre-t-num">Número <i>*</i></label><input id="gre-t-num" className="in" disabled={bloqueado} value={tercero.numero_documento} maxLength={15} onChange={e => setTercero({ ...tercero, numero_documento: e.target.value.trim() })} /></div>
          </div>
          <div className="f"><label htmlFor="gre-t-razon">Razón social o nombre <i>*</i></label><input id="gre-t-razon" className="in" disabled={bloqueado} value={tercero.razon_social} maxLength={250} onChange={e => setTercero({ ...tercero, razon_social: e.target.value })} /></div>
          <div className="f"><label htmlFor="gre-t-dir">Dirección de llegada <i>*</i></label><input id="gre-t-dir" className="in" disabled={bloqueado} value={tercero.direccion} maxLength={250} onChange={e => setTercero({ ...tercero, direccion: e.target.value })} /></div>
          <UbigeoSelector value={tercero.ubigeo} onChange={ubigeo => setTercero({ ...tercero, ubigeo })} />
        </>}
        {modalidad === '02' ? <div className="dos">
          <div className="f"><label htmlFor="gre-vehiculo">Vehículo (placa) <i>*</i></label><select id="gre-vehiculo" className="in" disabled={bloqueado} value={vehiculoId} onChange={e => { setVehiculoId(e.target.value); setConductorId(''); }}><option value="">Selecciona…</option>{vehiculos.map(v => <option key={v.id} value={v.id}>{v.placa}{v.descripcion ? ` · ${v.descripcion}` : ''}</option>)}</select></div>
          <div className="f"><label htmlFor="gre-conductor">Conductor <i>*</i></label><select id="gre-conductor" className="in" disabled={bloqueado} value={conductorId} onChange={e => setConductorId(e.target.value)}><option value="">{habitual ? `${habitual.nombres} ${habitual.apellidos}` : 'Selecciona…'}</option>{conductores.map(c => <option key={c.id} value={c.id}>{c.nombres} {c.apellidos} · Lic. {c.licencia}</option>)}</select></div>
        </div> : <div className="dos">
          <div className="f"><label htmlFor="gre-ruc">RUC del transportista <i>*</i></label><input id="gre-ruc" className="in" disabled={bloqueado} inputMode="numeric" maxLength={11} value={transportista.ruc} onChange={e => setTransportista({ ...transportista, ruc: e.target.value.replace(/\D/g, '') })} /></div>
          <div className="f"><label htmlFor="gre-razon">Razón social <i>*</i></label><input id="gre-razon" className="in" disabled={bloqueado} maxLength={250} value={transportista.razon_social} onChange={e => setTransportista({ ...transportista, razon_social: e.target.value })} /></div>
        </div>}
        {modalidad === '02' && !vehiculos.length && <p style={{ color: 'var(--txt2)' }}>Registra vehículos y conductores en <Link to="/maestros/transporte">Maestros → Transporte</Link>.</p>}
        <div className="dos">
          <div className="f"><label htmlFor="gre-peso">Peso bruto ({unidadPeso}) <i>*</i></label><span style={{ display: 'flex', gap: 4 }}><input id="gre-peso" className="in" disabled={bloqueado} inputMode="decimal" value={peso} onChange={e => setPeso(e.target.value.replace(',', '.'))} />
            {cat.unidades_peso.length > 1 && <select aria-label="Unidad de peso" className="in" style={{ width: 72, flex: 'none', padding: '0 4px' }} disabled={bloqueado} value={unidad} onChange={e => setUnidad(e.target.value)}>{cat.unidades_peso.map(u => <option key={u.codigo} value={u.codigo}>{u.codigo}</option>)}</select>}</span></div>
          <div className="f"><label htmlFor="gre-inicio">Inicio del traslado <i>*</i></label><input id="gre-inicio" className="in" type="date" disabled={bloqueado} value={fechaTraslado} min={hoy()} onChange={e => setFechaTraslado(e.target.value)} /></div>
        </div>
        {destino === 'PROYECTO' && <div className="f"><label htmlFor="gre-llegada">Dirección de llegada <i>*</i></label><input id="gre-llegada" className="in" readOnly value={proyecto ? proyecto.direccion ?? `Ubicación de ${proyecto.nombre} o de su proyecto principal` : ''} placeholder="Se toma del proyecto" /><small>Se toma del proyecto; se cambia en Maestros → Proyectos.</small></div>}
        <div className={requiereDescripcion ? 'dos' : ''}>
          <div className="f"><label htmlFor="gre-motivo">Motivo <i>*</i></label><select id="gre-motivo" className="in" disabled={bloqueado} value={motivo} onChange={e => setMotivo(e.target.value)}>{motivos.map(m => <option key={m.codigo} value={m.codigo}>{m.nombre}</option>)}</select></div>
          {requiereDescripcion && <div className="f"><label htmlFor="gre-descripcion">Descripción <i>*</i></label><input id="gre-descripcion" className="in" disabled={bloqueado} value={descripcion} maxLength={100} onChange={e => setDescripcion(e.target.value)} /></div>}
        </div>
        {!conEntrega && <><p style={{ color: 'var(--txt2)' }}>Un traslado entre almacenes no es una entrega a proyecto: se prepara solo la guía y no descuenta stock.</p>
          {guia ? <p role="status"><span className="st so">GRE {guia.numero ?? 'preparada'}: {guia.estado.replaceAll('_', ' ')}. No se envía a SUNAT.</span></p> : <button type="button" className="btn btp bmd" disabled={busy || !!disabled} onClick={() => void preparar()}>{busy ? 'Preparando…' : 'Preparar guía sin entrega'}</button>}
          {guia && guia.estado === 'VALIDADA' && <div className="stk"><div className="f"><label htmlFor="gre-serie-a">Serie GRE</label><select id="gre-serie-a" className="in" value={serieElegida} onChange={e => setSerieId(e.target.value)}><option value="">Selecciona…</option>{seriesEmpresa.map(s => <option key={s.id} value={s.id}>{s.serie}</option>)}</select></div><button type="button" className="btn btp bmd" disabled={busy || !serieElegida} onClick={() => void paso(() => reservarCorrelativo(guia.id, Number(serieElegida)))}>Reservar número</button></div>}
          {guia && guia.estado === 'CORRELATIVO_RESERVADO' && <GreEnvioPanel guiaId={guia.id} numero={guia.numero} />}
        </>}
      </>}
    </div>}
  </section>;
}
