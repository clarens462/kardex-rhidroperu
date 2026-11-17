import { useCallback, useEffect, useRef, useState } from 'react';
import axios from 'axios';
import { descargarCdrEnvio, descargarXmlEnvio, estadoEnvio, prepararEnvio, simularEnvio } from '../api/gre';
import type { RefObject } from 'react';
import type { EnvioGre, ErrorValidacionGre } from '../api/gre';
import { mensajeApi } from '../api/client';
import './GreEntregaSection.css';

const nuevaOperacion = () => (globalThis.crypto?.randomUUID?.() ?? '00000000-0000-4000-8000-' + Date.now().toString(16).padStart(12, '0').slice(-12));
const fecha = (v?: string) => v ? new Date(v).toLocaleString('es-PE') : '—';
const EVENTO: Record<string, string> = {
  PREPARAR: 'XML preparado y validado localmente', PENDIENTE: 'Registrado como pendiente de envío',
  ENVIO_INICIADO: 'Envío iniciado', ENVIO_RESULTADO: 'Resultado del envío registrado',
  CONSULTA_INICIADO: 'Consulta de ticket iniciada', CONSULTA_RESULTADO: 'Resultado de la consulta registrado',
  AUTH_FALLIDA_SIN_ENVIO: 'Autenticación fallida; no se envió', RECUPERAR_SIN_REENVIO: 'Recuperado tras interrupción, sin reenviar',
};
/** Technical outbox states (contracts.Estado); none of them is by itself a SUNAT verdict. */
const ESTADO: Record<string, string> = {
  PREPARADA: 'Preparado', PENDIENTE_ENVIO: 'Pendiente de envío', ENVIADA_CON_TICKET: 'Enviado, con ticket', EN_PROCESAMIENTO: 'En procesamiento',
  RESULTADO_VERIFICADO: 'Resultado verificado', ERROR_VALIDACION: 'Error de validación', ERROR_TRANSPORTE: 'Error de transporte (se reintentará)',
  RESULTADO_DESCONOCIDO: 'Resultado por revisar', RECHAZADA: 'Rechazado',
};

/** Result stage (backend gre5e/resultado.py) in the user's words. */
const RESULTADO: Record<string, string> = {
  PREPARADA: 'Preparado', EN_COLA: 'En cola de envío', ERROR_AUTENTICACION: 'Credenciales rechazadas: no se envió nada. Revisa la custodia de credenciales.',
  ENVIADA: 'Enviado, ticket recibido. Falta consultar el resultado.', PENDIENTE_SUNAT: 'SUNAT aún procesa la guía; se consultará de nuevo.',
  ACEPTADA: 'Aceptada', ACEPTADA_CON_OBSERVACIONES: 'Aceptada con observaciones', RECHAZADA: 'Rechazada', EXCEPCION: 'Excepción informada por SUNAT',
  ERROR_SUNAT: 'SUNAT informó un error de envío (sin CDR).', ERROR_TRANSPORTE: 'Error de comunicación; se reintentará la consulta.',
  REQUIERE_REVISION: 'Requiere revisión: el resultado no es concluyente y no se reenvía automáticamente.',
};
const VEREDICTO = new Set(['ACEPTADA', 'ACEPTADA_CON_OBSERVACIONES', 'RECHAZADA', 'EXCEPCION']);
/** DEMO simulator answers (gre5e/demo.py ESCENARIOS). */
const ESCENARIO: Record<string, string> = {
  ACEPTADA: 'Aceptada', OBSERVADA: 'Aceptada con observaciones', RECHAZADA: 'Rechazada', ERROR_SIN_CDR: 'Error de envío sin CDR',
  'PENDIENTE:2': 'Pendiente (2 consultas) y luego aceptada',
};
const CONSULTABLE = new Set(['ENVIADA', 'PENDIENTE_SUNAT', 'ERROR_SUNAT', 'ERROR_TRANSPORTE']);

/** States shown to the user. Only the first two can be produced locally; the rest need an authentic SUNAT answer. */
const ETAPAS: { clave: string; nombre: string; local: boolean }[] = [
  { clave: 'PREPARADA', nombre: 'Preparado', local: true },
  { clave: 'PENDIENTE_ENVIO', nombre: 'Pendiente de envío', local: true },
  { clave: 'ENVIADA', nombre: 'Enviado', local: false },
  { clave: 'TICKET', nombre: 'Ticket recibido', local: false },
  { clave: 'ACEPTADA', nombre: 'Aceptado por SUNAT', local: false },
  { clave: 'RECHAZADA', nombre: 'Rechazado por SUNAT', local: false },
];

/** Offline GRE preparation for a guide with a reserved number. No action here transmits anything to SUNAT. */
export function GreEnvioPanel({ guiaId, numero, auto = false, accion, onCambio }: {
  guiaId: number; numero: string | null;
  /** Inicia la preparación al montar, tras reservar el número. */
  auto?: boolean;
  /** La acción principal vive fuera del panel. */
  accion?: RefObject<(() => void) | null>;
  onCambio?: (estado: { preparado: boolean; error: string; busy: boolean; simulado: boolean; revision: boolean }) => void;
}) {
  const [envio, setEnvio] = useState<EnvioGre | null>(null), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const [errores, setErrores] = useState<ErrorValidacionGre[]>([]), [escenario, setEscenario] = useState('ACEPTADA');
  const operacion = useRef(nuevaOperacion());
  const cargar = useCallback(async () => {
    try { setEnvio(await estadoEnvio(guiaId)); } catch (e) { setError(mensajeApi(e, 'No se pudo consultar el estado de envío.')); }
  }, [guiaId]);
  useEffect(() => { void cargar(); }, [cargar]);
  const iniciado = useRef(false);
  useEffect(() => { if (accion) accion.current = () => void preparar(); });
  useEffect(() => { if (auto && !iniciado.current) { iniciado.current = true; void preparar(); } }, [auto]); // eslint-disable-line react-hooks/exhaustive-deps
  const preparado = !!envio && envio.estado !== 'SIN_PREPARAR';
  const simulado = preparado && !!envio?.simulado;
  const revision = preparado && (!['PREPARADA', 'PENDIENTE_ENVIO'].includes(envio?.estado ?? '') || !!envio?.ticket) && !envio?.aceptacion_sunat;
  useEffect(() => { onCambio?.({ preparado, error, busy, simulado, revision }); }, [onCambio, preparado, error, busy, simulado, revision]);

  async function preparar() {
    setBusy(true); setError(''); setErrores([]);
    try { setEnvio(await prepararEnvio(guiaId, operacion.current)); }
    catch (e) {
      const detail: unknown = axios.isAxiosError(e) ? e.response?.data?.detail : null;
      if (detail && typeof detail === 'object' && !Array.isArray(detail) && 'errores' in detail) {
        const d = detail as { mensaje?: string; errores?: ErrorValidacionGre[] };
        setError(d.mensaje ?? 'La guía no supera la validación.'); setErrores(d.errores ?? []);
      } else setError(mensajeApi(e, 'No se pudo preparar el envío.'));
    } finally { setBusy(false); }
  }
  async function simular() {
    setBusy(true); setError('');
    try { setEnvio(await simularEnvio(guiaId, escenario)); }
    catch (e) { setError(mensajeApi(e, 'No se pudo simular el envío.')); }
    finally { setBusy(false); }
  }
  async function descargar() {
    setError('');
    try {
      const url = URL.createObjectURL(await descargarXmlEnvio(guiaId)), link = document.createElement('a');
      link.href = url; link.download = `${envio?.simulado ? 'SIMULADO-' : ''}guia-${numero ?? guiaId}.xml`; link.click(); window.setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (e) { setError(mensajeApi(e, 'No se pudo descargar el XML.')); }
  }
  async function descargarCdr() {
    setError('');
    try {
      const url = URL.createObjectURL(await descargarCdrEnvio(guiaId)), link = document.createElement('a');
      link.href = url; link.download = `${envio?.simulado ? 'SIMULADO-' : ''}cdr-${numero ?? guiaId}.zip`; link.click(); window.setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (e) {
      // Blob responses hide the API detail: map the documented statuses explicitly.
      const status = axios.isAxiosError(e) ? e.response?.status : undefined;
      setError(status === 404 ? 'La guía aún no tiene CDR. Actualiza el estado más tarde.'
        : status === 409 ? 'La CDR no supera la verificación de integridad; no se descargó. Informa al administrador.'
          : mensajeApi(e, 'No se pudo descargar la CDR.'));
    }
  }

  const estado = envio?.estado ?? 'SIN_PREPARAR';
  // A synthetic (simulado) row never reached SUNAT: only the two local stages can be shown as done.
  const hechas = new Set<string>();
  if (estado !== 'SIN_PREPARAR') hechas.add('PREPARADA');
  if (estado !== 'SIN_PREPARAR' && estado !== 'PREPARADA') hechas.add('PENDIENTE_ENVIO');
  if (envio && !envio.simulado && envio.ticket) { hechas.add('ENVIADA'); hechas.add('TICKET'); }
  const resultado = envio?.resultado;
  // Official verdicts only with a policy-verified CDR (valido_sunat); a simulated verdict is shown apart, never as a SUNAT stage.
  if (envio && !envio.simulado && envio.aceptacion_sunat && resultado?.valido_sunat) hechas.add('ACEPTADA');
  if (envio && !envio.simulado && resultado?.valido_sunat && resultado.etapa === 'RECHAZADA') hechas.add('RECHAZADA');
  const ultima = ETAPAS.map(e => e.clave).filter(c => hechas.has(c)).pop();
  if (accion && !preparado) return <div className="gre-envio" aria-label="Preparación del envío a SUNAT" role={busy ? 'status' : undefined}>
    {busy ? <p>Preparando el envío, sin transmitir…</p> : <p>Número {numero}. Preparación local: no se transmite nada a SUNAT.</p>}
    {errores.length > 0 && <ul>{errores.map((x, i) => <li key={i}><strong>{x.codigo}</strong> · {x.descripcion}{x.ruta ? ` (${x.ruta})` : ''}</li>)}</ul>}
  </div>;
  return <div className="gre-envio" aria-label="Preparación del envío a SUNAT">
    <div className="gre-envio-head">
      <strong>Envío a SUNAT</strong>
      <span className="gre-envio-aviso">{envio && preparado && !envio.simulado
        ? 'Envío oficial: XML firmado con el certificado del emisor; el envío a SUNAT lo realiza el proceso autorizado.'
        : 'Preparación local: no se transmite nada a SUNAT. El XML de este entorno usa un certificado de prueba y no tiene validez tributaria.'}</span>
    </div>
    <ol className="gre-envio-etapas" aria-label="Estados del envío">
      {ETAPAS.map(e => <li key={e.clave} className={hechas.has(e.clave) ? 'is-done' : !e.local ? 'is-locked' : ''} aria-current={e.clave === ultima ? 'step' : undefined}>
        <span>{e.nombre}</span>{!e.local && !hechas.has(e.clave) && <small>{envio && preparado && !envio.simulado ? 'Pendiente de respuesta de SUNAT' : 'Requiere respuesta auténtica de SUNAT (no disponible)'}</small>}
      </li>)}
    </ol>
    {resultado && preparado && <div className="gre-envio-resultado" role="status" aria-live="polite">
      <strong>{resultado.fuente === 'SIMULACION' && VEREDICTO.has(resultado.etapa) ? `Simulación: ${RESULTADO[resultado.etapa] ?? resultado.etapa}` : (RESULTADO[resultado.etapa] ?? resultado.etapa)}</strong>
      {resultado.fuente === 'SIMULACION' && VEREDICTO.has(resultado.etapa) && <span> · CDR sintética del simulador, sin validez ante SUNAT.</span>}
      {resultado.valido_sunat && <span> · CDR de SUNAT verificada.</span>}
      {resultado.codigo_cdr && <span> · Código CDR {resultado.codigo_cdr}</span>}
      {resultado.codigos.length > 0 && <span> · Códigos SUNAT {resultado.codigos.join(', ')}</span>}
    </div>}
    {envio?.demo?.simulador && preparado && <div className="gre-envio-demo" role="region" aria-label="Simulador SUNAT de la DEMO">
      <strong>MODO DEMO: simulador local de SUNAT. Nada se envía a SUNAT y ningún documento tiene validez tributaria.</strong>
      {estado === 'PENDIENTE_ENVIO' && <label className="gre-envio-demo-escenario">Respuesta simulada
        <select className="in" value={escenario} onChange={e => setEscenario(e.target.value)} disabled={busy}>
          {envio.demo.escenarios.map(x => <option key={x} value={x}>{ESCENARIO[x] ?? x}</option>)}
        </select></label>}
      <div className="gre-actions">
        {estado === 'PENDIENTE_ENVIO' && <button type="button" className="erp-button erp-button-primary" disabled={busy} onClick={() => void simular()}>{busy ? 'Simulando…' : 'Simular envío'}</button>}
        {envio.ticket && !resultado?.tiene_cdr && CONSULTABLE.has(resultado?.etapa ?? '') && <button type="button" className="erp-button erp-button-primary" disabled={busy} onClick={() => void simular()}>{busy ? 'Consultando…' : 'Consultar resultado (simulado)'}</button>}
      </div>
      {envio.demo.verificacion_cdr && <p className="gre-envio-demo-cdr">Firma de la CDR {envio.demo.verificacion_cdr.firma_verificada ? 'verificada' : 'NO verificada'} contra la autoridad {envio.demo.verificacion_cdr.autoridad}. Validez tributaria: ninguna.</p>}
    </div>}
    {error && <div role="alert" className="gre-blockers"><strong>{error}</strong>{errores.length > 0 && <ul>{errores.map((x, i) => <li key={i}><strong>{x.codigo}</strong> · {x.descripcion}{x.ruta ? ` (${x.ruta})` : ''}</li>)}</ul>}</div>}
    {envio?.simulado && estado !== 'SIN_PREPARAR' && <p className="gre-envio-piloto" role="note">ENTORNO PILOTO — DOCUMENTO DE PRUEBA — NO ENVIADO A SUNAT. Validación local; no es una aceptación oficial.</p>}
    {estado === 'SIN_PREPARAR' ? <div className="gre-actions">
      <button type="button" className="erp-button erp-button-primary" disabled={busy} onClick={() => void preparar()}>{busy ? 'Preparando…' : 'Preparar envío (sin transmitir)'}</button>
    </div> : envio && <>
      <dl className="gre-envio-datos">
        <dt>Estado</dt><dd>{envio.simulado && resultado && VEREDICTO.has(resultado.etapa) ? 'Simulación terminada (CDR sintética)' : (ESTADO[estado] ?? estado)}</dd>
        <dt>Registrado</dt><dd>{fecha(envio.creado_en)}</dd>
        <dt>Hash XML</dt><dd><code>{envio.hash_xml}</code></dd>
        <dt>Hash ZIP</dt><dd><code>{envio.hash_zip}</code></dd>
        <dt>{envio.simulado ? 'Ticket de ensayo' : 'Ticket SUNAT'}</dt><dd>{envio.ticket ? (envio.simulado ? `${envio.ticket} (sintético, no emitido por SUNAT)` : envio.ticket) : 'Sin ticket (no se ha transmitido)'}</dd>
        <dt>Aceptación SUNAT</dt><dd>{envio.aceptacion_sunat ? 'Sí' : 'No'}</dd>
      </dl>
      <div className="gre-actions"><button type="button" className="erp-button" onClick={() => void descargar()}>Descargar XML preparado</button>
        {envio.ticket && (resultado?.tiene_cdr ?? true) && <button type="button" className="erp-button" onClick={() => void descargarCdr()}>{envio.simulado ? 'Descargar CDR de ensayo' : 'Descargar CDR'}</button>}
        <button type="button" className="erp-button" onClick={() => void cargar()}>Actualizar estado</button></div>
      <details className="gre-preview"><summary>Historial ({envio.historial.length})</summary>
        <ul className="gre-envio-historial">{envio.historial.map(h => <li key={h.version}><span>{fecha(h.en)}</span><span>{EVENTO[h.tipo] ?? h.tipo}</span></li>)}</ul>
      </details>
    </>}
  </div>;
}
