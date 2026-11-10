import { useEffect, useRef, useState } from 'react';
import { mensajeApi } from '../api/client';
import { AVISO_ENSAYO, aprobarGreSimulada, listarGreSimuladas, obtenerGreSimulada, pdfGreSimulada, responderGreSimulada } from '../api/greSimulada';
import type { CapacidadGreSimulada, EscenarioSimulado, FlujoGreSimulada, GreSimulada } from '../api/greSimulada';
import { ErpDataTable } from './erp/ErpDataTable';
import { ErpPrivateFilePreview } from './erp/ErpPrivateFilePreview';
import type { DocumentoPrivado } from './erp/ErpPrivateFilePreview';
import { ErpTaskDialog } from './erp/ErpTaskDialog';
import { EmitirGreSimuladaDialog } from './GreSimuladaEmision';
import './GreSimuladaPanel.css';

/** UAT-004: emisión SIMULADA de una GRE desde Entregas. Nada llega a SUNAT; el servidor exige la instancia de ensayo autorizada. */
export interface DatosEntregaSimulada { proyecto_id: number; proyecto_nombre: string; fecha: string; observacion: string | null; detalles: { producto_id: number; cantidad: number; codigo: string; descripcion: string; unidad: string }[] }

const clave = () => globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}-sim`;
const TONO: Record<GreSimulada['estado'], string> = { SIMULADA_PREPARADA: 'st sn', SIMULADA_ACEPTADA: 'st so', SIMULADA_RECHAZADA: 'st se', SIMULADA_ERROR_TECNICO: 'st sa2' };
const ETAPA: Record<FlujoGreSimulada['etapa'], string> = { PENDIENTE_RESPUESTA: 'GRE pendiente de respuesta simulada', RECHAZADA: 'GRE rechazada en simulación',
  PENDIENTE_APROBACION: 'Pendiente de aprobación interna', LISTA_PARA_SALIDA: 'Lista para salida de ensayo', SALIDA_EN_COLA: 'Salida sintética en cola', SALIDA_REGISTRADA: 'Salida sintética registrada' };
const TONO_FLUJO: Record<FlujoGreSimulada['etapa'], string> = { PENDIENTE_RESPUESTA: 'mi', RECHAZADA: 'me', PENDIENTE_APROBACION: 'mi sim-espera', LISTA_PARA_SALIDA: 'mo', SALIDA_EN_COLA: 'mi', SALIDA_REGISTRADA: 'mo' };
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

  const aceptada = gre.estado === 'SIMULADA_ACEPTADA', aprobada = gre.aprobada_por_id !== null, requiere = gre.requiere_aprobacion;
  const puedeAprobar = capacidad.puede_aprobar && gre.aprobable && gre.emitida_por_id !== usuarioId;
  const aproboYo = requiere && aprobada && gre.aprobada_por_id === usuarioId && gre.salida_disponible;
  const paso = (hecho: boolean, actual: boolean) => hecho ? 'hecho' : actual ? 'actual' : 'pendiente';
  // UAT-006: el mensaje es la etapa que el servidor deriva del estado persistido; nunca se pide un paso que ya consta como hecho.
  const flujo = gre.flujo;
  return <div className="sc stk sim-panel" aria-busy={ocupado}>
    <h3>GRE simulada <EtiquetaEnsayo /></h3>
    <div ref={estadoRef} tabIndex={-1} className="sim-estado" role="status">
      <strong>{gre.numero}</strong> <span className={TONO[gre.estado]}>{gre.estado_texto}</span>
    </div>
    <div className={`msg ${TONO_FLUJO[flujo.etapa]} sim-flujo`} role={flujo.etapa === 'RECHAZADA' ? 'alert' : 'status'} data-etapa={flujo.etapa}>
      <p><b>{ETAPA[flujo.etapa]}.</b> {flujo.texto}{flujo.etapa === 'RECHAZADA' && !soloLectura ? ' Puedes quitarla y emitir otra.' : ''}{aproboYo ? ' Aprobaste esta GRE: otra persona con permiso de entregas debe confirmar la salida.' : ''}</p>
    </div>
    <p className="sim-politica"><small>Aprobación interna: <b>{requiere ? 'obligatoria' : 'no requerida (ensayo)'}</b>
      {gre.politica_anterior_a_uat007 ? ' · GRE anterior a la configuración por empresa: rige la aprobación obligatoria.'
        : gre.politica_aprobacion !== gre.politica_vigente ? ` · Emitida con «${gre.politica_aprobacion_texto.toLowerCase()}»; la política cambió y rige la más estricta.` : '.'}
      {' '}No es la aceptación de SUNAT.</small></p>
    <ol className="sim-pasos" aria-label="Etapas del ensayo">
      <li className="hecho"><span>Emitir GRE simulada</span><small>{gre.emitida_por_nombre ?? 'Emitida'} · {gre.fecha_emision}</small></li>
      <li className="hecho"><span>Revisar documento</span><button type="button" className="btn" onClick={() => setDocumento(documentoSimulado(gre))}>Ver documento</button></li>
      <li className={paso(gre.estado !== 'SIMULADA_PREPARADA' && !gre.reintentable, gre.reintentable)}><span>Simular respuesta</span>
        {gre.reintentable && !soloLectura ? <div className="sim-acciones">{ESCENARIOS.map(([e, texto]) => <button key={e} type="button" className={e === 'ACEPTACION' ? 'btn btp' : 'btn'} disabled={ocupado || deshabilitado} onClick={() => responder(e)}>{gre.estado === 'SIMULADA_ERROR_TECNICO' && e === 'ACEPTACION' ? 'Reintentar: simular aceptación' : texto}</button>)}</div>
          : <small>{gre.respuestas.at(-1)?.escenario_texto ?? 'Sin respuesta'} · generada por el simulador local</small>}</li>
      <li className={paso(aprobada || (aceptada && !requiere), aceptada && requiere && !aprobada)}><span>{requiere ? 'Aprobación interna' : 'Aprobación interna: no requerida'}</span>
        {aprobada ? <small>Aprobada internamente por {gre.aprobada_por_nombre ?? 'un administrador'}</small>
          : !requiere ? <small>La política de tu organización no exige aprobación adicional en este ensayo.</small>
          : !aceptada ? <small>Se habilita con la aceptación simulada.</small>
          : puedeAprobar ? <button type="button" className="btn btp" disabled={ocupado} onClick={() => void ejecutar(() => aprobarGreSimulada(gre.id))}>Aprobar ensayo</button>
          : <><small>Pendiente de aprobación del responsable: un administrador distinto de quien emitió (Entregas → Ver GRE simuladas).</small><button type="button" className="btn" disabled={ocupado} onClick={actualizar}>Actualizar estado</button></>}</li>
      <li className={paso(flujo.etapa === 'SALIDA_REGISTRADA' || flujo.etapa === 'SALIDA_EN_COLA', gre.salida_disponible)}><span>Confirmar salida sintética</span>
        <small>{gre.salida === 'SALIDA_CONFIRMADA' ? `Movimiento #${gre.movimiento_id}` : gre.salida === 'SALIDA_REVERTIDA' ? `Movimiento #${gre.movimiento_id} anulado` : flujo.etapa === 'SALIDA_EN_COLA' ? 'En cola de inventario.'
          : gre.salida_disponible ? 'Usa el botón de confirmar, abajo.' : requiere ? 'Disponible tras la aceptación simulada y la aprobación interna.' : 'Disponible tras la aceptación simulada.'}</small></li>
      <li className={paso(false, gre.movimiento_id !== null)}><span>Consultar historial</span><button type="button" className="btn" onClick={() => setHistorial(true)}>Ver GRE simuladas</button></li>
    </ol>
    {error && <div className="msg me" role="alert"><p>{error}</p></div>}
    {gre.respuestas.length > 0 && <details className="fif"><summary>Respuestas simuladas ({gre.respuestas.length})</summary><ul className="sim-respuestas">
      {gre.respuestas.map(r => <li key={r.id}><b>{r.escenario_texto}</b> · {new Date(r.creado_en).toLocaleString('es-PE', { dateStyle: 'short', timeStyle: 'short' })}<br /><small>{r.codigo}: {r.mensaje}</small></li>)}
    </ul></details>}
    {!soloLectura && gre.movimiento_id === null && <button type="button" className="btn" disabled={ocupado || deshabilitado} onClick={() => onGre(null)}>Quitar esta GRE simulada</button>}
    {dialogos}
  </div>;
}

function GreSimuladasDialog({ capacidad, usuarioId, permitirUsar, onClose, onUsar, onVer }: {
  capacidad: CapacidadGreSimulada; usuarioId: number | null; permitirUsar: boolean; onClose: () => void; onUsar: (g: GreSimulada) => void; onVer: (g: GreSimulada) => void;
}) {
  const [filas, setFilas] = useState<GreSimulada[] | null>(null), [error, setError] = useState(''), [busy, setBusy] = useState(false), [aviso, setAviso] = useState('');
  const cargar = () => listarGreSimuladas().then(setFilas).catch(e => setError(mensajeApi(e)));
  useEffect(() => { void cargar(); }, []);
  async function aprobar(g: GreSimulada) {
    setBusy(true); setError(''); setAviso('');
    try { const nueva = await aprobarGreSimulada(g.id); setAviso(`Ensayo de ${nueva.numero} aprobado internamente. Otra persona con permiso de entregas puede confirmar la salida sintética.`); await cargar(); }
    catch (e) { setError(mensajeApi(e)); } finally { setBusy(false); }
  }
  const salida = (g: GreSimulada) => g.salida === 'SALIDA_CONFIRMADA' ? `Movimiento #${g.movimiento_id}` : g.salida === 'SALIDA_REVERTIDA' ? `Movimiento #${g.movimiento_id} anulado`
    : g.flujo.etapa === 'SALIDA_EN_COLA' ? 'En cola de inventario' : g.salida_disponible ? 'Lista para salida' : '—';
  return <ErpTaskDialog wide title="GRE simuladas" description="Historial de ensayos de esta instancia. Ninguna fue enviada a SUNAT." busy={busy} dirty={false} onClose={onClose}>
    <div className="sim-form">
      <div className="msg mi sim-banda" role="note"><p><b>Simulación de ensayo.</b> {AVISO_ENSAYO}</p></div>
      {aviso && <div className="msg mo" role="status"><p>{aviso}</p></div>}
      {error && <div className="msg me" role="alert"><p>{error}</p></div>}
      {filas === null ? <p role="status">Cargando…</p> : <ErpDataTable<GreSimulada> rows={filas} rowKey={g => g.id} caption="GRE simuladas" paginado={false} emptyState={<p>Aún no hay GRE simuladas.</p>} columns={[
        { key: 'numero', label: 'Número de ensayo', render: g => <><strong>{g.numero}</strong><small className="solo-movil"> · {g.proyecto_nombre}</small></> },
        { key: 'estado', label: 'Estado', render: g => <span className={TONO[g.estado]}>{g.estado_texto}</span> },
        { key: 'proyecto', label: 'Proyecto', className: 'c-oculta', render: g => g.proyecto_nombre },
        { key: 'aprobacion', label: 'Aprobación interna', render: g => g.aprobada_por_nombre ?? (!g.requiere_aprobacion ? 'No requerida (ensayo)' : g.aprobable ? 'Pendiente' : '—') },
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
