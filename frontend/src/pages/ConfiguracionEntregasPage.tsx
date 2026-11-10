import { useEffect, useRef, useState } from 'react';
import axios from 'axios';
import { mensajeApi } from '../api/client';
import { cambiarPoliticaAprobacion, consultarConfiguracionEntregas } from '../api/politicaAprobacion';
import type { ConfiguracionEntregas, VersionPolitica } from '../api/politicaAprobacion';
import type { PoliticaAprobacion } from '../api/greSimulada';
import { ErpDataTable } from '../components/erp/ErpDataTable';
import { ErpField, ErpFormSection } from '../components/erp/ErpForm';
import { useErpConfirmation } from '../components/erp/useErpConfirmation';
import './ConfiguracionEntregasPage.css';

/** UAT-007: Administración → Configuración de entregas. La pantalla solo propone; el servidor autoriza, valida y aplica la política. */
const clave = () => globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}-politica`;
const fecha = (iso: string) => new Date(iso).toLocaleString('es-PE', { dateStyle: 'medium', timeStyle: 'short' });

export function ConfiguracionEntregasPage() {
  const [config, setConfig] = useState<ConfiguracionEntregas | null>(null);
  const [politica, setPolitica] = useState<PoliticaAprobacion | ''>('');
  const [motivo, setMotivo] = useState('');
  const [responsable, setResponsable] = useState('');
  const [cargando, setCargando] = useState(true), [guardando, setGuardando] = useState(false);
  const [error, setError] = useState(''), [aviso, setAviso] = useState(''), [conflicto, setConflicto] = useState(false), [intentado, setIntentado] = useState(false);
  const [recarga, setRecarga] = useState(0);
  // Un intento conserva su clave: reintentar tras un fallo de red no registra otro cambio.
  const intento = useRef<{ firma: string; clave: string } | null>(null);
  const confirmacion = useErpConfirmation();

  useEffect(() => {
    const abort = new AbortController();
    setCargando(true); setError(''); setConflicto(false);
    consultarConfiguracionEntregas(abort.signal).then(c => { setConfig(c); setPolitica(''); setMotivo(''); setResponsable(''); setIntentado(false); })
      .catch(e => { if (!abort.signal.aborted) setError(mensaje(e)); }).finally(() => { if (!abort.signal.aborted) setCargando(false); });
    return () => abort.abort();
  }, [recarga]);

  const sucio = !!politica || motivo.trim() !== '' || responsable !== '';
  useEffect(() => {
    if (!sucio) return;
    const proteger = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ''; };
    window.addEventListener('beforeunload', proteger);
    return () => window.removeEventListener('beforeunload', proteger);
  }, [sucio]);

  if (cargando && !config) return <div className="cfg-entregas"><p role="status">Cargando configuración de entregas…</p></div>;
  if (!config) return <div className="cfg-entregas"><Encabezado />{error && <div className="cfg-error" role="alert">{error}</div>}
    <button type="button" className="erp-button" onClick={() => setRecarga(n => n + 1)}>Reintentar</button></div>;

  const actual = config.politicas.find(p => p.codigo === config.politica)!;
  const elegida = config.politicas.find(p => p.codigo === politica);
  const motivoValido = motivo.trim().length >= 10;
  const errores = { politica: !politica ? 'Elige la nueva política.' : politica === (config.registrada?.politica ?? 'APROBACION_OBLIGATORIA') ? 'Es la política registrada: elige otra.' : '',
    motivo: !motivoValido ? 'Explica el motivo en al menos 10 caracteres.' : '', responsable: !responsable ? 'Elige al responsable de la configuración.' : '' };
  const valido = !errores.politica && !errores.motivo && !errores.responsable;
  const editable = config.puede_editar && !guardando && !conflicto;

  async function revisar() {
    setIntentado(true); setAviso(''); setError('');
    if (!config || !valido || !elegida || !editable) return;
    const nombreResponsable = config.responsables.find(r => String(r.id) === responsable)?.nombre;
    const ok = await confirmacion.request({
      title: 'Confirmar cambio de política', confirmLabel: 'Confirmar cambio de política', cancelLabel: 'Volver a revisar',
      body: <div className="cfg-confirmacion">
        <dl><dt>Política actual</dt><dd>{config.politica_texto}</dd><dt>Nueva política</dt><dd>{elegida.texto}</dd>
          <dt>Responsable</dt><dd>{nombreResponsable}</dd><dt>Motivo</dt><dd>{motivo.trim()}</dd></dl>
        <ul>
          <li>Rige desde ahora para tu organización y queda en el historial y la auditoría.</li>
          <li>No modifica aprobaciones registradas ni aprueba operaciones pendientes{config.pendientes_de_aprobacion > 0 ? ` (${config.pendientes_de_aprobacion} GRE simulada${config.pendientes_de_aprobacion === 1 ? '' : 's'} esperando aprobación)` : ''}.</li>
          <li>Cada GRE ya emitida conserva la política con la que se emitió: rige siempre la más estricta.</li>
          {elegida.solo_ensayo && <li>Solo para esta instalación sintética de ensayo. No autoriza despachos reales ni contacta a SUNAT.</li>}
        </ul></div>,
    });
    if (!ok) return;
    const datos = { politica: elegida.codigo, motivo: motivo.trim(), responsable_id: Number(responsable), version_esperada: config.version };
    const firma = JSON.stringify(datos);
    if (intento.current?.firma !== firma) intento.current = { firma, clave: clave() };
    setGuardando(true);
    try {
      const nueva = await cambiarPoliticaAprobacion({ ...datos, confirmo: true, clave_idempotencia: intento.current.clave });
      intento.current = null; setConfig(nueva); setPolitica(''); setMotivo(''); setResponsable(''); setIntentado(false);
      setAviso(`Política actualizada: ${nueva.politica_texto} (versión ${nueva.version}).`);
    } catch (e) {
      setError(mensaje(e));
      if (axios.isAxiosError(e) && e.response?.status === 409 && /otra sesión/i.test(mensajeApi(e))) setConflicto(true);
    } finally { setGuardando(false); }
  }

  const registrada = config.registrada;
  return <div className="cfg-entregas" aria-busy={guardando}>
    <Encabezado />
    {error && <div className="cfg-error" role="alert">{error}{conflicto && <> <button type="button" className="erp-button" onClick={() => setRecarga(n => n + 1)}>Recargar configuración</button></>}</div>}
    {aviso && <p className="cfg-aviso" role="status">{aviso}</p>}
    <section className="cfg-tarjeta" aria-labelledby="cfg-actual">
      <h2 id="cfg-actual">Política actual</h2>
      <p className={`cfg-politica ${config.politica === 'APROBACION_OBLIGATORIA' ? 'obligatoria' : 'ensayo'}`}><strong>{actual.texto}</strong><span>{actual.descripcion}</span></p>
      <dl className="cfg-datos">
        <dt>Vigente desde</dt><dd>{registrada ? fecha(registrada.vigente_desde) : 'Predeterminada (sin cambios registrados)'}</dd>
        <dt>Establecida por</dt><dd>{registrada?.establecida_por_nombre ?? 'Configuración predeterminada de Kardex'}</dd>
        <dt>Responsable de configuración</dt><dd>{registrada?.responsable_nombre ?? '—'}</dd>
        <dt>Motivo del cambio</dt><dd>{registrada?.motivo ?? '—'}</dd>
        <dt>Versión</dt><dd>{config.version}</dd>
        <dt>Alcance</dt><dd>{config.alcance}</dd>
      </dl>
      {config.inactiva_fuera_de_ensayo && <p className="cfg-nota" role="note">La versión registrada es «sin aprobación adicional», pero esta instalación no está autorizada para ensayarla: el servidor aplica la aprobación obligatoria.</p>}
      {config.pendientes_de_aprobacion > 0 && <p className="cfg-nota">{config.pendientes_de_aprobacion} GRE simulada{config.pendientes_de_aprobacion === 1 ? '' : 's'} aceptada{config.pendientes_de_aprobacion === 1 ? '' : 's'} espera{config.pendientes_de_aprobacion === 1 ? '' : 'n'} aprobación. Un cambio de política no las aprueba.</p>}
      <p className="cfg-sunat">La aprobación interna es un control de tu organización. No es la aceptación de SUNAT ni la sustituye.</p>
    </section>

    {config.puede_editar ? <form className="cfg-tarjeta" noValidate onSubmit={e => { e.preventDefault(); void revisar(); }}>
      <ErpFormSection title="Cambiar política" description="El cambio exige motivo, responsable y confirmación explícita. Queda auditado.">
        <fieldset className="cfg-opciones" disabled={!editable}>
          <legend>Nueva política <span aria-hidden="true">*</span></legend>
          {config.politicas.map(p => {
            const registradaHoy = p.codigo === (registrada?.politica ?? 'APROBACION_OBLIGATORIA');
            return <label key={p.codigo} className={`cfg-opcion${politica === p.codigo ? ' elegida' : ''}${!p.disponible ? ' bloqueada' : ''}`}>
              <input type="radio" name="politica" value={p.codigo} checked={politica === p.codigo} disabled={!p.disponible || registradaHoy}
                aria-describedby={`cfg-${p.codigo}`} onChange={() => setPolitica(p.codigo)} />
              <span><strong>{p.texto}{registradaHoy ? ' · registrada' : ''}</strong>
                <small id={`cfg-${p.codigo}`}>{p.descripcion}{!p.disponible ? ' No disponible: esta instalación no está autorizada para ensayos sintéticos.' : ''}</small></span>
            </label>;
          })}
          {intentado && errores.politica && <p className="cfg-campo-error" role="alert">{errores.politica}</p>}
        </fieldset>
        <div className="cfg-campos">
          <ErpField label="Responsable de configuración" required error={intentado ? errores.responsable : undefined}>
            <select value={responsable} disabled={!editable} onChange={e => setResponsable(e.target.value)}>
              <option value="">Selecciona un administrador</option>
              {config.responsables.map(r => <option key={r.id} value={r.id}>{r.nombre}</option>)}
            </select>
          </ErpField>
          <ErpField label="Motivo del cambio" required hint={`${motivo.trim().length}/500 · mínimo 10 caracteres`} error={intentado ? errores.motivo : undefined} className="cfg-ancho">
            <textarea value={motivo} rows={3} maxLength={500} disabled={!editable} onChange={e => setMotivo(e.target.value)} />
          </ErpField>
        </div>
        <div className="cfg-acciones">
          <span>{guardando ? 'Guardando el cambio…' : sucio ? 'Tienes cambios sin confirmar.' : 'La política actual sigue vigente.'}</span>
          <div>
            {sucio && <button type="button" className="erp-button" disabled={guardando} onClick={() => { setPolitica(''); setMotivo(''); setResponsable(''); setIntentado(false); }}>Descartar</button>}
            <button type="submit" className="erp-button erp-button-primary" disabled={!editable || !sucio}>{guardando ? 'Guardando…' : 'Revisar y confirmar cambio'}</button>
          </div>
        </div>
      </ErpFormSection>
    </form> : <p className="cfg-nota">Solo lectura. Tu cuenta no tiene el permiso administrativo para cambiar esta política.</p>}

    <section className="cfg-tarjeta" aria-labelledby="cfg-historial">
      <h2 id="cfg-historial">Historial de modificaciones</h2>
      <ErpDataTable<VersionPolitica> rows={config.historial} rowKey={v => v.version} caption="Historial de la política de aprobación" paginado={config.historial.length > 10}
        emptyState={<p>Sin cambios registrados: rige la aprobación obligatoria predeterminada.</p>}
        mobileSummary={v => <><strong>v{v.version} · {v.politica_texto}</strong><small> · {fecha(v.vigente_desde)}</small></>}
        columns={[
          { key: 'version', label: 'Versión', render: v => `v${v.version}` },
          { key: 'fecha', label: 'Vigente desde', render: v => fecha(v.vigente_desde) },
          { key: 'cambio', label: 'Cambio', render: v => <>{v.politica_anterior_texto} → <strong>{v.politica_texto}</strong></> },
          { key: 'usuario', label: 'Establecida por', render: v => v.establecida_por_nombre ?? `#${v.establecida_por_id}` },
          { key: 'responsable', label: 'Responsable', render: v => v.responsable_nombre ?? `#${v.responsable_id}` },
          { key: 'motivo', label: 'Motivo', className: 'cfg-motivo', render: v => v.motivo },
        ]} />
    </section>
    {confirmacion.dialog}
  </div>;
}

function Encabezado() {
  return <header className="cfg-encabezado"><span>ADMINISTRACIÓN</span><h1>Configuración de entregas</h1>
    <p>Define si las salidas de almacén de tu organización necesitan una aprobación interna adicional. Los permisos, la validación documental y los controles de inventario se aplican siempre.</p></header>;
}

function mensaje(e: unknown) {
  if (axios.isAxiosError(e)) {
    if (e.response?.status === 401) return 'La sesión ha caducado. Vuelve a iniciar sesión.';
    if (e.response?.status === 403) return mensajeApi(e, 'Tu cuenta no tiene permiso para esta operación.');
  }
  return mensajeApi(e, 'No se pudo cargar o guardar la configuración de entregas. Intenta nuevamente.');
}
