import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { mensajeApi } from '../api/client';
import { capacidadesEmpresas, guardarEmpresa, listarEmpresas } from '../api/empresasGestionadas';
import {
  cambiarRevisionGre, cambiarSerieGre, crearSerieGre, empresasGre, estadoGre, guardarCertificadoGre, guardarCredencialesGre, verificarConexionGre,
} from '../api/greConfiguracion';
import type { EmpresaGre, EstadoConfiguracionGre, ResultadoVerificacion } from '../api/greConfiguracion';
import './GreConfiguracionPage.css';

/** Administración → Empresas → Conexión SUNAT GRE. La pantalla solo propone: el servidor autoriza, valida, cifra y nunca devuelve secretos. */
const PASOS = [
  { clave: 'datos_fiscales', nombre: 'Empresa registrada' }, { clave: 'aplicacion', nombre: 'Aplicación SUNAT' },
  { clave: 'credenciales', nombre: 'Credenciales' }, { clave: 'certificado', nombre: 'Certificado' },
  { clave: 'serie', nombre: 'Series' }, { clave: 'verificacion', nombre: 'Verificación' }, { clave: 'estado', nombre: 'Estado final' },
] as const;
type Paso = typeof PASOS[number]['clave'];
const RESULTADO: Record<string, string> = {
  AUTENTICACION_CORRECTA: 'Autenticación correcta', CREDENCIALES_RECHAZADAS: 'Credenciales rechazadas por SUNAT',
  PERMISOS_INSUFICIENTES: 'El usuario SOL no tiene permisos para GRE',
};
const fecha = (iso?: string | null) => iso ? new Date(iso).toLocaleString('es-PE', { dateStyle: 'medium', timeStyle: 'short' }) : '—';
const VACIAS = { client_id: '', client_secret: '', usuario_sol: '', clave_sol: '' };

export function GreConfiguracionPage() {
  const [empresas, setEmpresas] = useState<EmpresaGre[]>([]), [empresaId, setEmpresaId] = useState<number | null>(null);
  const [estado, setEstado] = useState<EstadoConfiguracionGre | null>(null), [paso, setPaso] = useState<Paso>('datos_fiscales');
  const [error, setError] = useState(''), [aviso, setAviso] = useState(''), [busy, setBusy] = useState(false);
  const [fiscal, setFiscal] = useState({ razon_social: '', domicilio_fiscal: '', ruc: '' }), [puedeEditarEmpresa, setPuedeEditarEmpresa] = useState(false);
  const [cred, setCred] = useState(VACIAS);
  const [archivo, setArchivo] = useState<File | null>(null), [claveCert, setClaveCert] = useState(''), [inputArchivo, setInputArchivo] = useState(0);
  const [nuevaSerie, setNuevaSerie] = useState(''), [revocando, setRevocando] = useState<string | null>(null);
  const [escenario, setEscenario] = useState('OK'), [confirmo, setConfirmo] = useState(false), [verif, setVerif] = useState<ResultadoVerificacion | null>(null);

  const cargar = useCallback(async (id: number) => {
    setError('');
    try {
      const e = await estadoGre(id); setEstado(e);
      setFiscal({ razon_social: e.empresa.razon_social ?? '', domicilio_fiscal: e.empresa.domicilio_fiscal ?? '', ruc: e.empresa.ruc ?? '' });
    } catch (e) { setEstado(null); setError(mensajeApi(e, 'No se pudo cargar la configuración de la empresa.')); }
  }, []);
  useEffect(() => {
    void empresasGre().then(lista => { setEmpresas(lista); if (lista.length) { setEmpresaId(lista[0].id); void cargar(lista[0].id); } })
      .catch(e => setError(mensajeApi(e, 'No se pudieron cargar las empresas.')));
    void capacidadesEmpresas().then(c => setPuedeEditarEmpresa(c.editar)).catch(() => setPuedeEditarEmpresa(false));
  }, [cargar]);
  /** Changing company clears every unsent value of the previous one (secrets included) before loading the new state. */
  function seleccionar(id: number) {
    setEmpresaId(id); setVerif(null); setCred(VACIAS); setClaveCert(''); setArchivo(null); setInputArchivo(n => n + 1); setRevocando(null); setConfirmo(false); setAviso('');
    void cargar(id);
  }

  async function accion(fn: () => Promise<unknown>, ok: string) {
    if (!empresaId) return;
    setBusy(true); setError(''); setAviso('');
    try { await fn(); setAviso(ok); await cargar(empresaId); }
    catch (e) {
      const detalle = (e as { response?: { data?: { detail?: { mensaje?: string; campos?: string[] } } } })?.response?.data?.detail;
      setError(detalle && typeof detalle === 'object' && detalle.campos ? `${detalle.mensaje} (${detalle.campos.join(', ')})` : mensajeApi(e, 'No se pudo completar la operación.'));
    } finally { setBusy(false); }
  }
  const puede = !!estado?.puede_configurar && !busy;

  async function guardarFiscal(ev: FormEvent) {
    ev.preventDefault();
    const actual = (await listarEmpresas()).find(x => x.id === empresaId);
    if (!actual) { setError('La empresa ya no está disponible.'); return; }
    await accion(() => guardarEmpresa({ nombre: actual.nombre, codigo: actual.codigo, tipo: actual.tipo, ruc: fiscal.ruc.trim() || null, razon_social: fiscal.razon_social.trim() || null,
      domicilio_fiscal: fiscal.domicilio_fiscal.trim() || null, direccion_documentos: actual.direccion_documentos ?? null, esperado_actualizado_en: actual.actualizado_en }, actual.id), 'Datos fiscales guardados.');
  }
  async function guardarCred(ev: FormEvent) {
    ev.preventDefault();
    const datos = { ...cred }; setCred(VACIAS);   // the secrets leave the page state before the request finishes
    await accion(() => guardarCredencialesGre(empresaId!, datos), 'Credenciales guardadas y cifradas. Esta revisión es la vigente.');
  }
  async function guardarCert(ev: FormEvent) {
    ev.preventDefault(); if (!archivo) return;
    const clave = claveCert; setClaveCert('');
    await accion(() => guardarCertificadoGre(empresaId!, archivo, clave), 'Certificado guardado. El archivo original no se puede volver a descargar.');
    setArchivo(null); setInputArchivo(n => n + 1);
  }
  async function verificar() {
    if (!empresaId) return;
    setBusy(true); setError(''); setAviso(''); setVerif(null);
    try { setVerif(await verificarConexionGre(empresaId, estado?.modo !== 'PRODUCCION' ? escenario : undefined)); setConfirmo(false); await cargar(empresaId); }
    catch (e) { setError(mensajeApi(e, 'No se pudo verificar la conexión.')); }
    finally { setBusy(false); }
  }

  const hecho = (p: Paso) => !!estado && (p === 'aplicacion' ? estado.pasos.credenciales : p === 'estado' ? estado.pasos.datos_fiscales && estado.pasos.credenciales && estado.pasos.certificado && estado.pasos.serie && estado.pasos.verificacion : !!estado.pasos[p as keyof EstadoConfiguracionGre['pasos']]);
  const e = estado;
  return <div className="gcfg">
    <header className="gcfg-head">
      <div><h1>Conexión SUNAT GRE</h1><p>Configura, empresa por empresa, la conexión con SUNAT para emitir guías de remisión electrónicas. Los secretos se guardan cifrados y nunca se vuelven a mostrar.</p></div>
      <label className="gcfg-empresa">Empresa
        <select className="in" value={empresaId ?? ''} onChange={ev => seleccionar(Number(ev.target.value))} aria-label="Empresa">
          {empresas.map(x => <option key={x.id} value={x.id}>{x.razon_social || x.nombre}{x.ruc ? ` · RUC ${x.ruc}` : ' · sin RUC'}</option>)}
        </select></label>
    </header>
    {e?.modo !== 'PRODUCCION' && e && <p className="gcfg-demo" role="note"><strong>{e.modo === 'DEMO' ? 'MODO DEMO' : 'INSTANCIA DE ENSAYO'}:</strong> las credenciales se guardan en la custodia de ensayo y la verificación usa el simulador local. Nada se envía a SUNAT.</p>}
    {!e?.puede_configurar && e && <p className="gcfg-nota" role="note">Puedes consultar el estado. Solo el administrador de la organización puede cambiar la configuración.</p>}
    {error && <div className="msg me" role="alert"><p>{error}</p></div>}
    {aviso && <div className="msg mi" role="status"><p>{aviso}</p></div>}
    {e && <div className="gcfg-cuerpo">
      <nav className="gcfg-pasos" aria-label="Pasos de la configuración"><ol>
        {PASOS.map((p, i) => <li key={p.clave}><button type="button" className={paso === p.clave ? 'is-actual' : ''} aria-current={paso === p.clave ? 'step' : undefined} onClick={() => setPaso(p.clave)}>
          <span className={hecho(p.clave) ? 'gcfg-marca is-ok' : 'gcfg-marca'} aria-hidden="true">{hecho(p.clave) ? '✓' : i + 1}</span>{p.nombre}<span className="sr-only">{hecho(p.clave) ? ' (completo)' : ' (pendiente)'}</span></button></li>)}
      </ol></nav>
      <section className="gcfg-panel" aria-live="polite">
        {paso === 'datos_fiscales' && <>
          <h2>1. Empresa registrada</h2>
          <dl className="gcfg-datos"><dt>Organización</dt><dd>{e.empresa.organizacion}</dd><dt>Empresa</dt><dd>{e.empresa.nombre}</dd>
            <dt>Tenant ID</dt><dd>{e.empresa.tenant_id}</dd><dt>Empresa ID</dt><dd>{e.empresa.empresa_id}</dd></dl>
          <form onSubmit={ev => void guardarFiscal(ev)} className="gcfg-form">
            <label>RUC <input className="in" inputMode="numeric" maxLength={11} value={fiscal.ruc} onChange={ev => setFiscal(f => ({ ...f, ruc: ev.target.value.replace(/\D/g, '') }))} disabled={!puedeEditarEmpresa || busy} required /></label>
            <label>Razón social legal (se usa en el XML) <input className="in" value={fiscal.razon_social} onChange={ev => setFiscal(f => ({ ...f, razon_social: ev.target.value }))} disabled={!puedeEditarEmpresa || busy} required /></label>
            <label>Domicilio fiscal <input className="in" value={fiscal.domicilio_fiscal} onChange={ev => setFiscal(f => ({ ...f, domicilio_fiscal: ev.target.value }))} disabled={!puedeEditarEmpresa || busy} required /></label>
            {puedeEditarEmpresa && <div className="gcfg-acciones"><button className="erp-button erp-button-primary" disabled={busy}>Guardar datos fiscales</button></div>}
          </form>
          {e.empresa.faltantes.length > 0 && <p className="gcfg-falta">Falta: {e.empresa.faltantes.join(', ')}.</p>}
          <h3>Puntos de partida</h3>
          <ul className="gcfg-lista">{e.empresa.puntos_de_partida.map(a => <li key={a.codigo}><strong>{a.codigo}</strong> · {a.nombre} · {a.direccion ?? 'sin dirección'} · ubigeo {a.ubigeo ?? '—'}</li>)}</ul>
        </>}
        {paso === 'aplicacion' && <>
          <h2>2. Registra la aplicación en SUNAT</h2>
          <p>El registro se hace en SUNAT, con la clave SOL del titular. Kardex no puede hacerlo por ti.</p>
          <ol className="gcfg-instrucciones">
            <li>Ingresa a <a href="https://www.sunat.gob.pe/" target="_blank" rel="noopener noreferrer">SUNAT Operaciones en Línea</a> con el RUC <strong>{e.empresa.ruc ?? '(registra el RUC)'}</strong>.</li>
            <li>Crea un usuario secundario SOL con el perfil de GRE (recomendado: no uses el usuario principal).</li>
            <li>Registra una aplicación de tipo API para el servicio de Guía de Remisión Electrónica.</li>
            <li>Copia el <strong>Client ID</strong> y el <strong>Client Secret</strong> que SUNAT muestra al registrar la aplicación.</li>
            <li>Vuelve aquí y continúa con el paso 3. Escribe los secretos tú mismo: no se los envíes a nadie.</li>
          </ol>
          <p>Documentación oficial: <a href="https://cpe.sunat.gob.pe/sites/default/files/inline-files/Manual_Servicios_GRE%20%281%29_0.pdf" target="_blank" rel="noopener noreferrer">Manual de servicios GRE (SUNAT)</a> ·{' '}
            <a href="https://cpe.sunat.gob.pe/sites/default/files/inline-files/Manual%20URL%20%E2%80%93%20GRE.xlsx" target="_blank" rel="noopener noreferrer">Manual de URL de GRE (SUNAT)</a></p>
        </>}
        {paso === 'credenciales' && <>
          <h2>3. Credenciales SUNAT</h2>
          <form onSubmit={ev => void guardarCred(ev)} className="gcfg-form" autoComplete="off">
            <label>Client ID <input className="in" value={cred.client_id} onChange={ev => setCred(c => ({ ...c, client_id: ev.target.value.trim() }))} disabled={!puede} required autoComplete="off" spellCheck={false} /></label>
            <label>Client Secret <input className="in" type="password" value={cred.client_secret} onChange={ev => setCred(c => ({ ...c, client_secret: ev.target.value }))} disabled={!puede} required autoComplete="new-password" /></label>
            <label>Usuario SOL <input className="in" value={cred.usuario_sol} onChange={ev => setCred(c => ({ ...c, usuario_sol: ev.target.value.trim() }))} disabled={!puede} required autoComplete="off" spellCheck={false} /></label>
            <label>Clave SOL <input className="in" type="password" value={cred.clave_sol} onChange={ev => setCred(c => ({ ...c, clave_sol: ev.target.value }))} disabled={!puede} required autoComplete="new-password" /></label>
            <p className="gcfg-ayuda">Cada vez que guardas se crea una revisión nueva y cifrada (rotación). La anterior queda disponible hasta que la revoques.</p>
            {e.puede_configurar && <div className="gcfg-acciones"><button className="erp-button erp-button-primary" disabled={!puede}>{busy ? 'Guardando…' : 'Guardar credenciales'}</button></div>}
          </form>
          <h3>Revisiones</h3>
          {e.credenciales.revisiones.length === 0 ? <p>Aún no hay credenciales guardadas.</p> :
            <table className="gcfg-tabla"><thead><tr><th>Revisión</th><th>Estado</th><th>Creada</th><th>Certificado</th><th><span className="sr-only">Acciones</span></th></tr></thead><tbody>
              {e.credenciales.revisiones.map(r => <tr key={r.revision}><td><code>{r.revision}</code></td><td>{r.estado === 'VIGENTE' ? 'Vigente' : r.estado === 'REVOCADA' ? 'Revocada' : 'Disponible'}</td>
                <td>{fecha(r.creada)}</td><td>{r.certificado ? 'Sí' : 'No'}</td>
                <td>{e.puede_configurar && r.estado === 'DISPONIBLE' && <button type="button" className="erp-button" disabled={busy} onClick={() => void accion(() => cambiarRevisionGre(e.empresa.empresa_id, r.revision, 'activar'), 'Revisión activada.')}>Usar esta</button>}
                  {e.puede_configurar && r.estado !== 'REVOCADA' && (revocando === r.revision
                    ? <button type="button" className="erp-button gcfg-peligro" disabled={busy} onClick={() => { setRevocando(null); void accion(() => cambiarRevisionGre(e.empresa.empresa_id, r.revision, 'revocar'), 'Revisión revocada de forma definitiva.'); }}>Confirmar revocación</button>
                    : <button type="button" className="erp-button" disabled={busy} onClick={() => setRevocando(r.revision)}>Revocar</button>)}</td></tr>)}
            </tbody></table>}
        </>}
        {paso === 'certificado' && <>
          <h2>4. Certificado digital</h2>
          {e.certificado ? <dl className="gcfg-datos"><dt>Titular</dt><dd>{e.certificado.titular}</dd><dt>Emisor</dt><dd>{e.certificado.emisor}</dd>
            <dt>Identificación</dt><dd>{e.certificado.identificador ?? '—'}</dd><dt>Vence</dt><dd>{fecha(e.certificado.vigente_hasta)}{e.certificado.vencido ? ' · VENCIDO' : ` · ${e.certificado.dias_restantes} días`}</dd>
            <dt>Estado</dt><dd>{e.certificado.vencido ? 'Vencido: renuévalo' : e.certificado.autofirmado ? 'Certificado sintético de ensayo (sin validez tributaria)' : 'Configurado'}</dd></dl>
            : <p>Aún no hay certificado.</p>}
          <form onSubmit={ev => void guardarCert(ev)} className="gcfg-form">
            <label>Archivo .p12 o .pfx <input key={inputArchivo} className="in" type="file" accept=".p12,.pfx,application/x-pkcs12" onChange={ev => setArchivo(ev.target.files?.[0] ?? null)} disabled={!puede} required /></label>
            <label>Contraseña del certificado <input className="in" type="password" value={claveCert} onChange={ev => setClaveCert(ev.target.value)} disabled={!puede} required autoComplete="new-password" /></label>
            <p className="gcfg-ayuda">Se valida que el certificado esté vigente y corresponda al RUC (o al DNI del titular si el RUC es de persona natural). El archivo original no se puede descargar después.</p>
            {e.puede_configurar && <div className="gcfg-acciones"><button className="erp-button erp-button-primary" disabled={!puede || !archivo}>{e.certificado ? 'Renovar certificado' : 'Guardar certificado'}</button></div>}
          </form>
        </>}
        {paso === 'serie' && <>
          <h2>5. Series GRE</h2>
          <p>Tipo de guía: <strong>GRE Remitente (09)</strong>. GRE Transportista: no disponible en esta versión.</p>
          {e.series.length === 0 ? <p>Aún no hay series.</p> :
            <table className="gcfg-tabla"><thead><tr><th>Serie</th><th>Último número</th><th>Siguiente</th><th>Números usados</th><th>Estado</th><th><span className="sr-only">Acciones</span></th></tr></thead><tbody>
              {e.series.map(s => <tr key={s.id}><td><strong>{s.serie}</strong></td><td>{s.ultimo_correlativo}</td><td>{s.serie}-{s.siguiente}</td><td>{s.numeros_usados}</td><td>{s.activo ? 'Activa' : 'Inactiva'}</td>
                <td>{e.puede_configurar && <button type="button" className="erp-button" disabled={busy} onClick={() => void accion(() => cambiarSerieGre(e.empresa.empresa_id, s.id, !s.activo), s.activo ? 'Serie desactivada.' : 'Serie activada.')}>{s.activo ? 'Desactivar' : 'Activar'}</button>}</td></tr>)}
            </tbody></table>}
          {e.puede_configurar && <form className="gcfg-form gcfg-en-linea" onSubmit={ev => { ev.preventDefault(); const s = nuevaSerie; void accion(() => crearSerieGre(e.empresa.empresa_id, s), `Serie ${s.toUpperCase()} registrada (no consume números).`).then(() => setNuevaSerie('')); }}>
            <label>Nueva serie <input className="in" value={nuevaSerie} maxLength={4} placeholder="T001" onChange={ev => setNuevaSerie(ev.target.value.toUpperCase())} disabled={!puede} required pattern="T[A-Z0-9]{3}" /></label>
            <button className="erp-button erp-button-primary" disabled={!puede}>Agregar serie</button></form>}
        </>}
        {paso === 'verificacion' && <>
          <h2>6. Verificar conexión con SUNAT</h2>
          <p>Solo prueba la autenticación: no emite guías ni envía XML. El token no se guarda ni se muestra.{e.modo !== 'PRODUCCION' && <strong> En {e.modo === 'DEMO' ? 'DEMO' : 'ensayo'} se usa el simulador local.</strong>}</p>
          {e.modo !== 'PRODUCCION' && <label className="gcfg-form">Respuesta simulada
            <select className="in" value={escenario} onChange={ev => setEscenario(ev.target.value)} disabled={!puede}><option value="OK">Autenticación correcta</option><option value="CREDENCIALES_RECHAZADAS">Credenciales rechazadas</option></select></label>}
          <label className="gcfg-check"><input type="checkbox" checked={confirmo} onChange={ev => setConfirmo(ev.target.checked)} disabled={!puede} /> Confirmo que deseo verificar la autenticación de esta empresa.</label>
          {e.puede_configurar && <div className="gcfg-acciones"><button type="button" className="erp-button erp-button-primary" disabled={!puede || !confirmo || e.credenciales.estado !== 'ACTIVA'} onClick={() => void verificar()}>{busy ? 'Verificando…' : 'Verificar conexión con SUNAT'}</button></div>}
          {verif && <p className={verif.resultado === 'AUTENTICACION_CORRECTA' ? 'msg mi' : 'msg me'} role="status">{verif.simulado ? 'Simulación: ' : ''}{RESULTADO[verif.resultado] ?? verif.resultado} · {fecha(verif.fecha)}</p>}
          {e.verificacion && <p>Última verificación: {e.verificacion.modo === 'SIMULADO' ? 'simulación, ' : ''}{RESULTADO[e.verificacion.resultado ?? ''] ?? e.verificacion.resultado} · {fecha(e.verificacion.fecha)}</p>}
        </>}
        {paso === 'estado' && <>
          <h2>7. Estado de la configuración</h2>
          <ul className="gcfg-estado">
            <li className={e.pasos.datos_fiscales ? 'is-ok' : ''}>Datos fiscales {e.pasos.datos_fiscales ? 'completos' : `incompletos (${e.empresa.faltantes.join(', ')})`}</li>
            <li className={e.pasos.credenciales ? 'is-ok' : ''}>Credenciales {e.pasos.credenciales ? `guardadas (revisión ${e.credenciales.revision_vigente}, custodia ${e.credenciales.custodia})` : 'pendientes'}</li>
            <li className={e.pasos.verificacion ? 'is-ok' : ''}>Autenticación {e.pasos.verificacion ? `verificada${e.verificacion?.modo === 'SIMULADO' ? ' (simulada)' : ''}` : 'sin verificar'}</li>
            <li className={e.pasos.certificado ? 'is-ok' : ''}>Certificado digital {e.pasos.certificado ? `válido hasta ${fecha(e.certificado?.vigente_hasta)}` : 'pendiente o vencido'}</li>
            <li className={e.pasos.serie ? 'is-ok' : ''}>Serie {e.pasos.serie ? 'configurada' : 'pendiente'}</li>
            <li className={e.pasos.confianza_cdr ? 'is-ok' : ''}>Verificación de CDR: {e.pasos.confianza_cdr ? 'certificado de SUNAT registrado' : 'pendiente (lo registra el operador con evidencia auténtica)'}</li>
            <li className={e.pasos.emision_real ? 'is-ok' : 'is-bloqueo'}>Emisión real: {e.emision_real === 'AUTORIZADA' ? 'autorizada' : 'deshabilitada (requiere autorización expresa; obtener un token no la activa)'}</li>
          </ul>
        </>}
      </section>
    </div>}
  </div>;
}
