import { useEffect, useRef, useState } from 'react';
import { mensajeApi } from '../api/client';
import { AVISO_ENSAYO, aprobarGreSimulada, contextoGreSimulada, emitirGreSimulada, listarGreSimuladas, obtenerGreSimulada, pdfGreSimulada, responderGreSimulada, ubigeoInei } from '../api/greSimulada';
import type { CapacidadGreSimulada, ContextoGreSimulada, EscenarioSimulado, GreSimulada, LugarInei } from '../api/greSimulada';
import { ErpDataTable } from './erp/ErpDataTable';
import { ErpField, ErpFormActions } from './erp/ErpForm';
import { ErpPrivateFilePreview } from './erp/ErpPrivateFilePreview';
import type { DocumentoPrivado } from './erp/ErpPrivateFilePreview';
import { ErpTaskDialog } from './erp/ErpTaskDialog';
import './GreSimuladaPanel.css';

/** UAT-004: emisión SIMULADA de una GRE desde Entregas. Nada llega a SUNAT; el servidor exige la instancia de ensayo autorizada. */
export interface DatosEntregaSimulada { proyecto_id: number; proyecto_nombre: string; fecha: string; observacion: string | null; detalles: { producto_id: number; cantidad: number; codigo: string; descripcion: string; unidad: string }[] }

const clave = () => globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}-sim`;
const DOCUMENTOS = [['6', 'RUC'], ['1', 'DNI'], ['4', 'Carnet de extranjería'], ['7', 'Pasaporte']];
const TONO: Record<GreSimulada['estado'], string> = { SIMULADA_PREPARADA: 'st sn', SIMULADA_ACEPTADA: 'st so', SIMULADA_RECHAZADA: 'st se', SIMULADA_ERROR_TECNICO: 'st sa2' };
const ESCENARIOS: [EscenarioSimulado, string][] = [['ACEPTACION', 'Simular aceptación'], ['RECHAZO', 'Simular rechazo'], ['ERROR_TECNICO', 'Simular error técnico']];
const documentoSimulado = (g: GreSimulada): DocumentoPrivado => ({ nombre: `${g.numero}-SIMULADO.pdf`, cargar: () => pdfGreSimulada(g.id) });

function EtiquetaEnsayo() { return <span className="sim-etiqueta">Ensayo · simulación</span>; }

export function GreSimuladaPanel({ capacidad, usuarioId, datos, faltantes, gre, onGre, soloLectura, deshabilitado, onUsar }: {
  capacidad: CapacidadGreSimulada; usuarioId: number | null; datos: () => DatosEntregaSimulada | null; faltantes: string[];
  gre: GreSimulada | null; onGre: (g: GreSimulada | null) => void; soloLectura: boolean; deshabilitado: boolean; onUsar: (g: GreSimulada) => void;
}) {
  const [emitiendo, setEmitiendo] = useState<DatosEntregaSimulada | null>(null);
  const [historial, setHistorial] = useState(false);
  const [documento, setDocumento] = useState<DocumentoPrivado | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');
  // Una respuesta pendiente conserva su clave: reintentar tras un fallo de red no registra otra.
  const pendiente = useRef<{ escenario: EscenarioSimulado; clave: string } | null>(null);
  const estadoRef = useRef<HTMLDivElement>(null);
  useEffect(() => { pendiente.current = null; }, [gre?.id]);

  async function ejecutar(accion: () => Promise<GreSimulada>) {
    setOcupado(true); setError('');
    try { onGre(await accion()); estadoRef.current?.focus(); return true; } catch (e) { setError(mensajeApi(e)); return false; } finally { setOcupado(false); }
  }
  const responder = (escenario: EscenarioSimulado) => {
    if (!gre) return;
    if (pendiente.current?.escenario !== escenario) pendiente.current = { escenario, clave: clave() };
    const intento = pendiente.current;
    void ejecutar(() => responderGreSimulada(gre.id, escenario, intento.clave)).then(ok => { if (ok) pendiente.current = null; });
  };
  const actualizar = () => gre && void ejecutar(() => obtenerGreSimulada(gre.id));

  if (!capacidad.habilitado) return null;
  const dialogos = <>
    {emitiendo && <EmitirGreSimuladaDialog datos={emitiendo} onClose={() => setEmitiendo(null)} onEmitida={g => { setEmitiendo(null); onGre(g); }} />}
    {historial && <GreSimuladasDialog capacidad={capacidad} usuarioId={usuarioId} permitirUsar={!soloLectura && !gre} onClose={() => setHistorial(false)}
      onUsar={g => { setHistorial(false); onUsar(g); }} onVer={g => setDocumento(documentoSimulado(g))} />}
    <ErpPrivateFilePreview documento={documento} onClose={() => setDocumento(null)} />
  </>;

  if (!gre) return <div className="sc stk sim-panel">
    <h3>GRE simulada <EtiquetaEnsayo /></h3>
    <p className="sim-nota">Prepara una guía de ensayo con los datos de esta entrega para recorrer todo el proceso. No se envía a SUNAT.</p>
    {!soloLectura && capacidad.puede_emitir && <>
      <button type="button" className="btn" disabled={deshabilitado || faltantes.length > 0} onClick={() => { const d = datos(); if (d) setEmitiendo(d); }}>Emitir GRE simulada</button>
      {faltantes.length > 0 && <small>Para emitirla falta: {faltantes.join(', ')}.</small>}
    </>}
    <button type="button" className="btn" onClick={() => setHistorial(true)}>Ver GRE simuladas</button>
    {dialogos}
  </div>;

  const aceptada = gre.estado === 'SIMULADA_ACEPTADA', aprobada = gre.aprobada_por_id !== null;
  const puedeAprobar = capacidad.puede_aprobar && gre.aprobable && gre.emitida_por_id !== usuarioId;
  const paso = (hecho: boolean, actual: boolean) => hecho ? 'hecho' : actual ? 'actual' : 'pendiente';
  return <div className="sc stk sim-panel" aria-busy={ocupado}>
    <h3>GRE simulada <EtiquetaEnsayo /></h3>
    <div ref={estadoRef} tabIndex={-1} className="sim-estado" role="status">
      <strong>{gre.numero}</strong> <span className={TONO[gre.estado]}>{gre.estado_texto}</span>
    </div>
    <ol className="sim-pasos" aria-label="Etapas del ensayo">
      <li className="hecho"><span>Emitir GRE simulada</span><small>{gre.emitida_por_nombre ?? 'Emitida'} · {gre.fecha_emision}</small></li>
      <li className="hecho"><span>Revisar documento</span><button type="button" className="btn" onClick={() => setDocumento(documentoSimulado(gre))}>Ver documento</button></li>
      <li className={paso(gre.estado !== 'SIMULADA_PREPARADA' && !gre.reintentable, gre.reintentable)}><span>Simular respuesta</span>
        {gre.reintentable && !soloLectura ? <div className="sim-acciones">{ESCENARIOS.map(([e, texto]) => <button key={e} type="button" className={e === 'ACEPTACION' ? 'btn btp' : 'btn'} disabled={ocupado || deshabilitado} onClick={() => responder(e)}>{gre.estado === 'SIMULADA_ERROR_TECNICO' && e === 'ACEPTACION' ? 'Reintentar: simular aceptación' : texto}</button>)}</div>
          : <small>{gre.respuestas.at(-1)?.escenario_texto ?? 'Sin respuesta'} · generada por el simulador local</small>}</li>
      <li className={paso(aprobada, aceptada && !aprobada)}><span>Aprobar ensayo</span>
        {aprobada ? <small>Aprobó {gre.aprobada_por_nombre ?? 'un administrador'}</small>
          : !aceptada ? <small>Requiere aceptación simulada.</small>
          : puedeAprobar ? <button type="button" className="btn btp" disabled={ocupado} onClick={() => void ejecutar(() => aprobarGreSimulada(gre.id))}>Aprobar ensayo</button>
          : <><small>Debe aprobarlo un administrador distinto de quien emitió (Entregas → Ver GRE simuladas).</small><button type="button" className="btn" disabled={ocupado} onClick={actualizar}>Actualizar estado</button></>}</li>
      <li className={paso(gre.movimiento_id !== null, gre.salida_disponible)}><span>Confirmar salida sintética</span>
        <small>{gre.salida === 'SALIDA_CONFIRMADA' ? `Movimiento #${gre.movimiento_id}` : gre.salida === 'SALIDA_REVERTIDA' ? `Movimiento #${gre.movimiento_id} anulado` : gre.salida_disponible ? 'Usa el botón de confirmar, abajo.' : 'Disponible tras la aprobación.'}</small></li>
      <li className={paso(false, gre.movimiento_id !== null)}><span>Consultar historial</span><button type="button" className="btn" onClick={() => setHistorial(true)}>Ver GRE simuladas</button></li>
    </ol>
    {gre.estado === 'SIMULADA_RECHAZADA' && <div className="msg me" role="alert"><p><b>Rechazo simulado.</b> Esta GRE simulada no sustenta la salida: no saldrá stock con ella.{!soloLectura && ' Puedes quitarla y emitir otra.'}</p></div>}
    {gre.estado === 'SIMULADA_ERROR_TECNICO' && <div className="msg me" role="alert"><p><b>Error técnico simulado.</b> No hubo envío ni salida de stock. Reintenta la respuesta simulada: no se duplica nada.</p></div>}
    {error && <div className="msg me" role="alert"><p>{error}</p></div>}
    {gre.respuestas.length > 0 && <details className="fif"><summary>Respuestas simuladas ({gre.respuestas.length})</summary><ul className="sim-respuestas">
      {gre.respuestas.map(r => <li key={r.id}><b>{r.escenario_texto}</b> · {new Date(r.creado_en).toLocaleString('es-PE', { dateStyle: 'short', timeStyle: 'short' })}<br /><small>{r.codigo}: {r.mensaje}</small></li>)}
    </ul></details>}
    {!soloLectura && gre.movimiento_id === null && <button type="button" className="btn" disabled={ocupado || deshabilitado} onClick={() => onGre(null)}>Quitar esta GRE simulada</button>}
    {dialogos}
  </div>;
}

const VACIO = { empresa_id: '', motivo: '13', motivo_descripcion: '', dest_tipo: '6', dest_numero: '', dest_nombre: '', partida_ubigeo: '', partida_direccion: '', partida_est: '',
  llegada_ubigeo: '', llegada_direccion: '', llegada_est: '', peso: '', unidad_peso: 'KGM', modalidad: '02', m1l: false, transp_ruc: '', transp_nombre: '',
  placa: '', cond_tipo: '1', cond_numero: '', cond_nombre: '', licencia: '', observacion: '' };

function EmitirGreSimuladaDialog({ datos, onClose, onEmitida }: { datos: DatosEntregaSimulada; onClose: () => void; onEmitida: (g: GreSimulada) => void }) {
  const [ctx, setCtx] = useState<ContextoGreSimulada | null>(null);
  const [f, setF] = useState({ ...VACIO, observacion: datos.observacion ?? '' });
  const [lugares, setLugares] = useState<Record<string, LugarInei | null>>({});
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [dirty, setDirty] = useState(false);
  const claveEmision = useRef(clave());
  const errorRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    void contextoGreSimulada().then(c => {
      setCtx(c);
      setF(v => ({ ...v, empresa_id: c.empresas.length === 1 ? String(c.empresas[0].id) : v.empresa_id, partida_ubigeo: c.almacen?.partida?.ubigeo ?? '', partida_direccion: c.almacen?.partida?.direccion ?? '' }));
    }).catch(e => setError(mensajeApi(e)));
  }, []);
  const pendientes = [f.partida_ubigeo, f.llegada_ubigeo].filter(c => /^[0-9]{6}$/.test(c) && !(c in lugares));
  useEffect(() => {
    for (const c of pendientes) void ubigeoInei(c).then(l => setLugares(x => ({ ...x, [c]: l }))).catch(() => setLugares(x => ({ ...x, [c]: null })));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- solo códigos nuevos
  }, [pendientes.join()]);
  useEffect(() => { if (error) errorRef.current?.focus(); }, [error]);
  const motivo = ctx?.catalogo.motivos.find(m => m.codigo === f.motivo);
  const empresa = ctx?.empresas.find(e => String(e.id) === f.empresa_id);
  const set = (cambio: Partial<typeof VACIO>) => { setF(v => ({ ...v, ...cambio })); setDirty(true); claveEmision.current = clave(); };
  const pista = (c: string) => !c ? 'Seis dígitos del directorio INEI.' : !/^[0-9]{6}$/.test(c) ? 'Seis dígitos, con ceros iniciales.' : !(c in lugares) ? 'Buscando en el directorio INEI…'
    : lugares[c] ? `${lugares[c]!.distrito}, ${lugares[c]!.provincia}, ${lugares[c]!.departamento}` : 'No existe en el directorio INEI vigente.';

  async function enviar() {
    if (!ctx || !motivo) return;
    const punto = (ubigeo: string, direccion: string, est: string) => ({ ubigeo, direccion: direccion.trim(), establecimiento: est || null });
    const traslado: Record<string, unknown> = { motivo: f.motivo, motivo_descripcion: motivo.requiere_descripcion ? f.motivo_descripcion.trim() : null, modalidad: f.modalidad,
      destinatario: { tipo_documento: f.dest_tipo, documento: f.dest_numero.trim(), nombre: f.dest_nombre.trim() },
      partida: punto(f.partida_ubigeo, f.partida_direccion, motivo.establecimientos ? f.partida_est : ''),
      llegada: motivo.llegada || f.llegada_ubigeo ? punto(f.llegada_ubigeo, f.llegada_direccion, motivo.establecimientos ? f.llegada_est : '') : null,
      peso_bruto: f.peso, unidad_peso: f.unidad_peso, vehiculo_m1_l: f.m1l };
    if (f.modalidad === '01' && !f.m1l) traslado.transportista = { ruc: f.transp_ruc.trim(), razon_social: f.transp_nombre.trim() };
    if (f.modalidad === '02' && !f.m1l) { traslado.vehiculo = { placa: f.placa.trim().toUpperCase() }; traslado.conductor = { tipo_documento: f.cond_tipo, documento: f.cond_numero.trim(), nombre: f.cond_nombre.trim(), licencia: f.licencia.trim().toUpperCase() }; }
    setBusy(true); setError('');
    try {
      onEmitida(await emitirGreSimulada({ clave_idempotencia: claveEmision.current, empresa_id: Number(f.empresa_id), proyecto_id: datos.proyecto_id, fecha_traslado: datos.fecha,
        observacion: f.observacion.trim() || null, detalles: datos.detalles.map(d => ({ producto_id: d.producto_id, cantidad: d.cantidad })), traslado }));
    } catch (e) { setError(mensajeApi(e)); } finally { setBusy(false); }
  }

  return <ErpTaskDialog wide title="Emitir GRE simulada" description="Ensayo local: no se envía a SUNAT, no tiene validez tributaria y no autoriza un traslado real." busy={busy} dirty={dirty} onClose={onClose}
    discardDescription="Los datos del traslado se descartarán. No se generó ninguna GRE simulada.">
    <form className="sim-form" onSubmit={e => { e.preventDefault(); void enviar(); }}>
      <div className="msg mi sim-banda" role="note"><p><b>Simulación de ensayo.</b> {AVISO_ENSAYO} Numeración ficticia: {ctx?.numeracion ?? 'ENSAYO-SIM-NNNNNN'}.</p></div>
      {error && <div ref={errorRef} tabIndex={-1} className="msg me" role="alert"><p><b>No se generó la GRE simulada.</b> {error}</p></div>}
      <section aria-labelledby="sim-entrega"><h3 id="sim-entrega">De la entrega</h3>
        <dl className="grd2 kv"><div><dt>Proyecto</dt><dd>{datos.proyecto_nombre}</dd></div><div><dt>Inicio del traslado</dt><dd>{datos.fecha}</dd></div><div><dt>Almacén de origen</dt><dd>{ctx?.almacen?.codigo ?? '—'}</dd></div></dl>
        <table className="mk" aria-label="Bienes de la GRE simulada"><thead><tr><th scope="col">Producto</th><th scope="col">Unidad</th><th scope="col" className="n">Cantidad</th></tr></thead>
          <tbody>{datos.detalles.map(d => <tr key={d.producto_id}><td>{d.codigo} {d.descripcion}</td><td>{d.unidad}</td><td className="n">{d.cantidad}</td></tr>)}</tbody></table>
        <small>Para cambiar proyecto, fecha o materiales, cierra esta ventana y edita la entrega.</small>
      </section>
      <fieldset disabled={busy || !ctx} className="almacenes-form">
        <legend>Datos del traslado</legend>
        <ErpField label="Empresa emisora (de la instancia de ensayo)" required><select className="erp-select" value={f.empresa_id} onChange={e => set({ empresa_id: e.target.value })}><option value="">Elige la empresa</option>{ctx?.empresas.map(e => <option key={e.id} value={e.id}>{e.razon_social ?? e.nombre} · RUC {e.ruc}</option>)}</select></ErpField>
        <ErpField label="Motivo de traslado" required hint={motivo ? (motivo.nota_salida ?? `Catálogo 20 de SUNAT · ${ctx?.catalogo.version}. 08, 09 y 19 no están disponibles.`) : 'Cargando el catálogo oficial…'}>
          <select className="erp-select" value={f.motivo} onChange={e => set({ motivo: e.target.value })}>{(ctx?.catalogo.motivos ?? []).map(m => <option key={m.codigo} value={m.codigo} disabled={!m.registro || !m.salida}>{m.codigo} · {m.descripcion}{!m.registro ? ' (no disponible)' : !m.salida ? ' (no sustenta salida)' : ''}</option>)}</select></ErpField>
        {motivo?.requiere_descripcion && <ErpField label="Descripción del motivo" required><input required minLength={3} maxLength={100} value={f.motivo_descripcion} onChange={e => set({ motivo_descripcion: e.target.value })} /></ErpField>}
        <ErpField label="Tipo de documento del destinatario" required><select className="erp-select" value={f.dest_tipo} onChange={e => set({ dest_tipo: e.target.value })}>{DOCUMENTOS.map(([c, n]) => <option key={c} value={c}>{n}</option>)}</select></ErpField>
        <ErpField label="Documento del destinatario" required hint={motivo?.destinatario === 'IGUAL' ? 'Este motivo exige que el destinatario sea la misma empresa emisora.' : motivo?.destinatario === 'DISTINTO' ? 'Este motivo exige un destinatario distinto de la empresa emisora.' : undefined}>
          <input required maxLength={15} value={f.dest_numero} onChange={e => set({ dest_numero: e.target.value.trim() })} /></ErpField>
        <ErpField label="Nombre o razón social del destinatario" required><input required maxLength={250} value={f.dest_nombre} onChange={e => set({ dest_nombre: e.target.value })} /></ErpField>
        {empresa && motivo?.destinatario !== 'DISTINTO' && <button type="button" className="btn" onClick={() => set({ dest_tipo: '6', dest_numero: empresa.ruc, dest_nombre: empresa.razon_social ?? empresa.nombre })}>Usar la empresa emisora como destinatario</button>}
        <ErpField label="Ubigeo de partida" required hint={pista(f.partida_ubigeo)}><input required inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={f.partida_ubigeo} onChange={e => set({ partida_ubigeo: e.target.value.trim() })} /></ErpField>
        <ErpField label="Dirección de partida" required><input required minLength={3} maxLength={500} value={f.partida_direccion} onChange={e => set({ partida_direccion: e.target.value })} /></ErpField>
        {motivo?.establecimientos && <ErpField label="Establecimiento de partida" required hint="Código de establecimiento anexo (4 dígitos)."><input required inputMode="numeric" pattern="[0-9]{4}" maxLength={4} value={f.partida_est} onChange={e => set({ partida_est: e.target.value })} /></ErpField>}
        <ErpField label="Ubigeo de llegada" required={motivo?.llegada !== false} hint={pista(f.llegada_ubigeo)}><input required={motivo?.llegada !== false} inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={f.llegada_ubigeo} onChange={e => set({ llegada_ubigeo: e.target.value.trim() })} /></ErpField>
        <ErpField label="Dirección de llegada" required={motivo?.llegada !== false}><input required={motivo?.llegada !== false || !!f.llegada_ubigeo} minLength={3} maxLength={500} value={f.llegada_direccion} onChange={e => set({ llegada_direccion: e.target.value })} /></ErpField>
        {motivo?.establecimientos && <ErpField label="Establecimiento de llegada" required hint="Código de establecimiento anexo (4 dígitos)."><input required inputMode="numeric" pattern="[0-9]{4}" maxLength={4} value={f.llegada_est} onChange={e => set({ llegada_est: e.target.value })} /></ErpField>}
        <ErpField label="Peso bruto total" required><input required inputMode="decimal" pattern="[0-9]+([.][0-9]{1,3})?" value={f.peso} onChange={e => set({ peso: e.target.value.trim() })} /></ErpField>
        <ErpField label="Unidad de peso" required><select className="erp-select" value={f.unidad_peso} onChange={e => set({ unidad_peso: e.target.value })}>{(ctx?.unidades_peso ?? [{ codigo: 'KGM', nombre: 'Kilogramos' }]).map(u => <option key={u.codigo} value={u.codigo}>{u.nombre}</option>)}</select></ErpField>
        <ErpField label="Modalidad de transporte" required><select className="erp-select" value={f.modalidad} onChange={e => set({ modalidad: e.target.value })}>{(ctx?.modalidades ?? []).map(m => <option key={m.codigo} value={m.codigo}>{m.codigo} · {m.nombre}</option>)}</select></ErpField>
        <label className="sim-check"><input type="checkbox" checked={f.m1l} onChange={e => set({ m1l: e.target.checked })} /> Vehículo de categoría M1 o L (sin datos de transporte)</label>
        {f.modalidad === '01' && !f.m1l && <>
          <ErpField label="RUC del transportista" required><input required inputMode="numeric" pattern="[0-9]{11}" maxLength={11} value={f.transp_ruc} onChange={e => set({ transp_ruc: e.target.value.trim() })} /></ErpField>
          <ErpField label="Razón social del transportista" required><input required maxLength={250} value={f.transp_nombre} onChange={e => set({ transp_nombre: e.target.value })} /></ErpField>
        </>}
        {f.modalidad === '02' && !f.m1l && <>
          <ErpField label="Placa del vehículo" required><input required minLength={6} maxLength={8} value={f.placa} onChange={e => set({ placa: e.target.value.toUpperCase() })} /></ErpField>
          <ErpField label="Tipo de documento del conductor" required><select className="erp-select" value={f.cond_tipo} onChange={e => set({ cond_tipo: e.target.value })}>{DOCUMENTOS.filter(([c]) => c !== '6').map(([c, n]) => <option key={c} value={c}>{n}</option>)}</select></ErpField>
          <ErpField label="Documento del conductor" required><input required maxLength={15} value={f.cond_numero} onChange={e => set({ cond_numero: e.target.value.trim() })} /></ErpField>
          <ErpField label="Nombre del conductor" required><input required maxLength={250} value={f.cond_nombre} onChange={e => set({ cond_nombre: e.target.value })} /></ErpField>
          <ErpField label="Licencia del conductor" required><input required minLength={9} maxLength={10} value={f.licencia} onChange={e => set({ licencia: e.target.value.toUpperCase() })} /></ErpField>
        </>}
        <ErpField label="Observaciones"><textarea maxLength={500} value={f.observacion} onChange={e => set({ observacion: e.target.value })} /></ErpField>
      </fieldset>
      <ErpFormActions><button type="submit" className="erp-button erp-button-primary" disabled={busy || !ctx}>{busy ? 'Generando…' : 'Emitir GRE simulada'}</button><button type="button" className="erp-button" disabled={busy} onClick={onClose}>Cancelar</button></ErpFormActions>
    </form>
  </ErpTaskDialog>;
}

function GreSimuladasDialog({ capacidad, usuarioId, permitirUsar, onClose, onUsar, onVer }: {
  capacidad: CapacidadGreSimulada; usuarioId: number | null; permitirUsar: boolean; onClose: () => void; onUsar: (g: GreSimulada) => void; onVer: (g: GreSimulada) => void;
}) {
  const [filas, setFilas] = useState<GreSimulada[] | null>(null), [error, setError] = useState(''), [busy, setBusy] = useState(false), [aviso, setAviso] = useState('');
  const cargar = () => listarGreSimuladas().then(setFilas).catch(e => setError(mensajeApi(e)));
  useEffect(() => { void cargar(); }, []);
  async function aprobar(g: GreSimulada) {
    setBusy(true); setError(''); setAviso('');
    try { const nueva = await aprobarGreSimulada(g.id); setAviso(`Ensayo de ${nueva.numero} aprobado. Quien emitió ya puede confirmar la salida sintética.`); await cargar(); }
    catch (e) { setError(mensajeApi(e)); } finally { setBusy(false); }
  }
  const salida = (g: GreSimulada) => g.salida === 'SALIDA_CONFIRMADA' ? `Movimiento #${g.movimiento_id}` : g.salida === 'SALIDA_REVERTIDA' ? `Movimiento #${g.movimiento_id} anulado` : g.salida_disponible ? 'Lista para salida' : '—';
  return <ErpTaskDialog wide title="GRE simuladas" description="Historial de ensayos de esta instancia. Ninguna fue enviada a SUNAT." busy={busy} dirty={false} onClose={onClose}>
    <div className="sim-form">
      <div className="msg mi sim-banda" role="note"><p><b>Simulación de ensayo.</b> {AVISO_ENSAYO}</p></div>
      {aviso && <div className="msg mo" role="status"><p>{aviso}</p></div>}
      {error && <div className="msg me" role="alert"><p>{error}</p></div>}
      {filas === null ? <p role="status">Cargando…</p> : <ErpDataTable<GreSimulada> rows={filas} rowKey={g => g.id} caption="GRE simuladas" paginado={false} emptyState={<p>Aún no hay GRE simuladas.</p>} columns={[
        { key: 'numero', label: 'Número de ensayo', render: g => <><strong>{g.numero}</strong><small className="solo-movil"> · {g.proyecto_nombre}</small></> },
        { key: 'estado', label: 'Estado', render: g => <span className={TONO[g.estado]}>{g.estado_texto}</span> },
        { key: 'proyecto', label: 'Proyecto', className: 'c-oculta', render: g => g.proyecto_nombre },
        { key: 'aprobacion', label: 'Aprobación', render: g => g.aprobada_por_nombre ?? (g.aprobable ? 'Pendiente' : '—') },
        { key: 'salida', label: 'Salida', render: salida },
        { key: 'acciones', label: 'Acciones', render: g => <div className="sim-acciones">
          <button type="button" className="btn" onClick={() => onVer(g)} aria-label={`Ver documento ${g.numero}`}>Ver documento</button>
          {capacidad.puede_aprobar && g.aprobable && g.emitida_por_id !== usuarioId && <button type="button" className="btn btp" disabled={busy} onClick={() => void aprobar(g)} aria-label={`Aprobar ensayo ${g.numero}`}>Aprobar ensayo</button>}
          {permitirUsar && g.salida_disponible && <button type="button" className="btn btp" onClick={() => onUsar(g)} aria-label={`Usar ${g.numero} en esta entrega`}>Usar en esta entrega</button>}
        </div> },
      ]} />}
    </div>
  </ErpTaskDialog>;
}
