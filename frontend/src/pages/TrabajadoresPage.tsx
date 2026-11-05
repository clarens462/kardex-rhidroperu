import { useEffect, useRef, useState } from 'react';
import { useSearchParams, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { useCapacidadesConfiguracion } from '../hooks/useCapacidadesConfiguracion';
import { ImportarTrabajadores } from '../components/onboarding/ImportarTrabajadores';
import { mensajeApi } from '../api/client';
import { invalidarLecturasSesion } from '../api/lecturasSesion';
import { cambiarEstadoPersonalHse, guardarCargoHse, guardarTrabajadorHse, listarCargosHse, listarTrabajadoresHse } from '../api/personalHse';
import type { CargoHse, CargoHseDatos, TrabajadorHse, TrabajadorHseDatos } from '../api/personalHse';
import { ErpDataTable } from '../components/erp/ErpDataTable';
import { ErpField, ErpFormActions, ErpFormSection } from '../components/erp/ErpForm';
import { ErpConfirmationDialog, ErpPageHeader, ErpState, ErpStatusBadge } from '../components/erp/ErpFeedback';
import './TrabajadoresPage.css';
import './MaestrosCatalogPolish.css';

const trabajadorVacio: TrabajadorHseDatos = { documento: null, nombre_completo: '', cargo_id: null, area: null, telefono: null, fecha_ingreso: null, observacion: null };
type Edicion = { tipo: 'trabajadores'; id?: number; datos: TrabajadorHseDatos } | { tipo: 'cargos'; id?: number; datos: CargoHseDatos };
type CambioEstado = { tipo: 'trabajadores' | 'cargos'; id: number; nombre: string; activo: boolean };

export function TrabajadoresPage() {
  const { usuario } = useAuth();
  const location = useLocation();
  const tab = new URLSearchParams(location.search).get('tab') === 'cargos' ? 'cargos' : 'trabajadores';
  const view = location.pathname.startsWith('/maestros/') ? location.pathname : `${location.pathname}:${tab}`;
  return <CatalogoPersonal key={`${usuario?.id}:${usuario?.tenant_id}:${localStorage.getItem('kardex_access_token')}:${view}`} />;
}

function CatalogoPersonal() {
  const location = useLocation(), navigate = useNavigate(), caps = useCapacidadesConfiguracion();
  const maestro = location.pathname.startsWith('/maestros/');
  const [params, setParams] = useSearchParams();
  const tab = maestro ? location.pathname.endsWith('/cargos') ? 'cargos' : 'trabajadores' : params.get('tab') === 'cargos' ? 'cargos' : 'trabajadores';
  const polish = maestro && tab === 'trabajadores';
  const [importOpen, setImportOpen] = useState(false);
  const [importBusy, setImportBusy] = useState(false);
  const [trabajadores, setTrabajadores] = useState<TrabajadorHse[]>([]);
  const [cargos, setCargos] = useState<CargoHse[]>([]);
  const [cargando, setCargando] = useState(true);
  const [version, setVersion] = useState(0);
  const [errorTrabajadores, setErrorTrabajadores] = useState('');
  const [errorCargos, setErrorCargos] = useState('');
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');
  const [ocupado, setOcupado] = useState(false);
  const [edicion, setEdicion] = useState<Edicion | null>(null);
  const [cambio, setCambio] = useState<CambioEstado | null>(null);
  const [estado, setEstado] = useState('activos');
  const [cargoFiltro, setCargoFiltro] = useState('');
  const [cargoNuevo, setCargoNuevo] = useState<string | null>(null);
  const lock = useRef(false);
  const formRef = useRef<HTMLElement>(null);
  const errorRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let active = true;
    setCargando(true);
    Promise.allSettled([tab === 'trabajadores' ? listarTrabajadoresHse() : Promise.resolve([]), listarCargosHse()]).then(([personal, puestos]) => {
      if (!active) return;
      if (personal.status === 'fulfilled') { setTrabajadores(personal.value); setErrorTrabajadores(''); }
      else { setTrabajadores([]); setErrorTrabajadores(mensajeApi(personal.reason)); }
      if (puestos.status === 'fulfilled') { setCargos(puestos.value); setErrorCargos(''); }
      else { setCargos([]); setErrorCargos(mensajeApi(puestos.reason)); }
      setCargando(false);
    });
    return () => { active = false; };
  }, [version, tab]);
  useEffect(() => {
    if (params.get('accion') !== 'nuevo' || tab !== 'trabajadores' || !caps?.['trabajadores.crear']) return;
    editarTrabajador();
    setParams(previous => { const next = new URLSearchParams(previous); next.delete('accion'); return next; }, { replace: true });
  }, [params, tab, caps, setParams]);
  const edicionTipo = edicion?.tipo;
  const edicionId = edicion?.id;
  useEffect(() => { if (edicionTipo) formRef.current?.focus(); }, [edicionTipo, edicionId]);
  useEffect(() => { if (error && !cambio) errorRef.current?.focus(); }, [error, cambio]);
  const recargar = () => { invalidarLecturasSesion(); setCargando(true); setVersion(actual => actual + 1); };
  function cambiarTab(tipo: 'trabajadores' | 'cargos') {
    if (maestro) { navigate('/maestros/' + tipo); setEdicion(null); setError(''); setAviso(''); return; }
    setParams(actual => { const next = new URLSearchParams(actual); next.set('tab', tipo); return next; });
    setEdicion(null); setError(''); setAviso(''); setEstado('activos');
  }
  function editarTrabajador(item?: TrabajadorHse) {
    setError(''); setAviso('');
    setCargoNuevo(null);
    setEdicion({ tipo: 'trabajadores', id: item?.id, datos: item ? { documento: item.documento, nombre_completo: item.nombre_completo, cargo_id: item.cargo_id, area: item.area, telefono: item.telefono, fecha_ingreso: item.fecha_ingreso, observacion: item.observacion } : { ...trabajadorVacio } });
  }
  function editarCargo(item?: CargoHse) {
    setError(''); setAviso(''); setEdicion({ tipo: 'cargos', id: item?.id, datos: { nombre: item?.nombre ?? '', descripcion: item?.descripcion ?? null } });
  }
  function campoTrabajador<K extends keyof TrabajadorHseDatos>(key: K, value: TrabajadorHseDatos[K]) {
    setEdicion(actual => actual?.tipo === 'trabajadores' ? { ...actual, datos: { ...actual.datos, [key]: value } } : actual);
  }
  async function crearCargoRapido() {
    const nombre = (cargoNuevo ?? '').trim().replace(/\s+/g, ' ');
    if (nombre.length < 2) { setError('Escribe el nombre del cargo (mínimo 2 caracteres).'); return; }
    const existente = cargos.find(item => item.nombre.toLocaleLowerCase() === nombre.toLocaleLowerCase());
    if (existente?.activo) { campoTrabajador('cargo_id', existente.id); setCargoNuevo(null); setError(''); return; }
    if (lock.current) return;
    lock.current = true; setOcupado(true); setError('');
    try {
      const creado = await guardarCargoHse({ nombre, descripcion: null });
      invalidarLecturasSesion();
      setCargos(actual => [...actual, creado]); campoTrabajador('cargo_id', creado.id); setCargoNuevo(null);
    } catch (e) { setError(mensajeApi(e)); }
    finally { lock.current = false; setOcupado(false); }
  }
  function campoCargo(key: keyof CargoHseDatos, value: string | null) {
    setEdicion(actual => actual?.tipo === 'cargos' ? { ...actual, datos: { ...actual.datos, [key]: value } } : actual);
  }
  async function guardar() {
    if (!edicion || lock.current) return;
    lock.current = true; setOcupado(true); setError('');
    try {
      if (edicion.tipo === 'trabajadores') await guardarTrabajadorHse({ ...edicion.datos, nombre_completo: edicion.datos.nombre_completo.trim() }, edicion.id, trabajadores.find(item => item.id === edicion.id), maestro);
      else await guardarCargoHse({ ...edicion.datos, nombre: edicion.datos.nombre.trim() }, edicion.id);
      setEdicion(null); setAviso(edicion.id === undefined ? 'Registro creado correctamente.' : 'Cambios guardados correctamente.'); recargar();
    } catch (e) { setError(mensajeApi(e)); }
    finally { lock.current = false; setOcupado(false); }
  }
  async function confirmarEstado() {
    if (!cambio || lock.current) return;
    lock.current = true; setOcupado(true); setError('');
    try { await cambiarEstadoPersonalHse(cambio.tipo, cambio.id, cambio.activo); setCambio(null); setAviso(cambio.activo ? 'Registro reactivado.' : 'Registro desactivado.'); recargar(); }
    catch (e) { setError(mensajeApi(e)); }
    finally { lock.current = false; setOcupado(false); }
  }
  const coincideEstado = (activo: boolean) => estado === 'todos' || activo === (estado === 'activos');
  const controles = ocupado || cargando || importBusy;
  const editar = edicion?.tipo === 'trabajadores' ? edicion.datos : null;
  return <div className={`erp-page personal-hse-page${maestro && tab === 'trabajadores' ? ' maestro-trabajadores' : ''}`} aria-busy={ocupado}>
    <ErpPageHeader module={maestro ? 'Maestros' : 'HSE'} title={tab === 'cargos' ? 'Cargos' : 'Trabajadores'} description={tab === 'cargos' ? 'Catálogo de cargos compartido con HSE. Un cargo describe el puesto de trabajo; no concede un rol de acceso.' : polish ? 'Gestiona tu equipo y sus cargos, compartidos con HSE.' : 'Maestro compartido con HSE para dotaciones EPP y seguimiento de seguridad. Registro manual o importación Excel independiente.'}
      actions={<div className="personal-hse-actions"><button type="button" className="erp-button" disabled={controles} onClick={recargar}>Actualizar</button>
        {polish && caps?.['trabajadores.crear'] && <><button type="button" className="erp-button" aria-expanded={importOpen} aria-controls="importar-trabajadores" disabled={controles || !!edicion} onClick={() => setImportOpen(value => !value)}>Importar Excel</button>
          <button type="button" className="erp-button erp-button-primary" disabled={controles || !!edicion} onClick={() => { setImportOpen(false); editarTrabajador(); }}>Nuevo trabajador</button></>}
      </div>} />
    <nav className="personal-hse-tabs" aria-label="Gestión de personal">
      <button type="button" className={`erp-button ${tab === 'trabajadores' ? 'erp-button-primary' : ''}`} aria-current={tab === 'trabajadores' ? 'page' : undefined} disabled={ocupado || importBusy || !!edicion} onClick={() => cambiarTab('trabajadores')}>Trabajadores</button>
      <button type="button" className={`erp-button ${tab === 'cargos' ? 'erp-button-primary' : ''}`} aria-current={tab === 'cargos' ? 'page' : undefined} disabled={ocupado || importBusy || !!edicion} onClick={() => cambiarTab('cargos')}>Cargos</button>
    </nav>
    {polish && caps?.['trabajadores.crear'] && <ImportarTrabajadores onDone={recargar} expanded={importOpen} onExpandedChange={setImportOpen} onBusyChange={setImportBusy} hideTrigger />}
    {aviso && <p role="status" className="personal-hse-notice">{aviso}</p>}
    {error && !cambio && <div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="Revisa la operación" description={error} /></div>}
    {edicion && <section ref={formRef} tabIndex={-1} className="personal-hse-form" aria-label="Formulario de personal">
      <ErpFormSection title={`${edicion.id === undefined ? 'Nuevo' : 'Editar'} ${edicion.tipo === 'trabajadores' ? 'trabajador' : 'cargo'}`} description="Los campos con asterisco son obligatorios. Los cambios se validan con el servidor.">
        <form onSubmit={e => { e.preventDefault(); void guardar(); }}>
          {editar ? <div className="personal-hse-grid">
            <ErpField label="Nombre completo" required><input autoComplete="name" minLength={2} maxLength={200} value={editar.nombre_completo} disabled={ocupado} onChange={e => campoTrabajador('nombre_completo', e.target.value)} /></ErpField>
            <ErpField label="Documento"><input maxLength={20} value={editar.documento ?? ''} disabled={ocupado} onChange={e => campoTrabajador('documento', e.target.value || null)} /></ErpField>
            <ErpField label="Cargo" required={maestro} hint={errorCargos || (maestro ? 'Puesto de trabajo; no concede accesos.' : 'Opcional. Sin cargo no se aplican matrices EPP.')}><select required={maestro} value={editar.cargo_id ?? ''} disabled={ocupado || !!errorCargos} onChange={e => campoTrabajador('cargo_id', Number(e.target.value) || null)}>
              <option value="">{maestro ? 'Selecciona un cargo' : 'Sin cargo'}</option>{cargos.filter(item => item.activo || item.id === editar.cargo_id).map(item => <option key={item.id} value={item.id}>{item.nombre}{item.activo ? '' : ' (inactivo)'}</option>)}
            </select></ErpField>
            {caps?.['cargos.crear'] && (cargoNuevo === null ? <div className="personal-hse-cargo-rapido"><button type="button" className="erp-button" disabled={ocupado} onClick={() => setCargoNuevo('')}>+ Crear cargo</button></div> :
              <div className="personal-hse-cargo-rapido"><ErpField label="Nombre del nuevo cargo"><input autoFocus minLength={2} maxLength={150} value={cargoNuevo} disabled={ocupado} onChange={e => setCargoNuevo(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); void crearCargoRapido(); } if (e.key === 'Escape') setCargoNuevo(null); }} /></ErpField>
                <button type="button" className="erp-button erp-button-primary" disabled={ocupado} onClick={() => void crearCargoRapido()}>Crear y seleccionar</button><button type="button" className="erp-button" disabled={ocupado} onClick={() => setCargoNuevo(null)}>Cancelar</button></div>)}
            <ErpField label="Área"><input maxLength={100} value={editar.area ?? ''} disabled={ocupado} onChange={e => campoTrabajador('area', e.target.value || null)} /></ErpField>
            <ErpField label="Teléfono"><input type="tel" autoComplete="tel" maxLength={30} value={editar.telefono ?? ''} disabled={ocupado} onChange={e => campoTrabajador('telefono', e.target.value || null)} /></ErpField>
            <ErpField label="Fecha de ingreso"><input type="date" value={editar.fecha_ingreso ?? ''} disabled={ocupado} onChange={e => campoTrabajador('fecha_ingreso', e.target.value || null)} /></ErpField>
            <ErpField label="Observación" className="personal-hse-wide"><textarea value={editar.observacion ?? ''} disabled={ocupado} onChange={e => campoTrabajador('observacion', e.target.value || null)} /></ErpField>
          </div> : edicion.tipo === 'cargos' && <div className="personal-hse-grid">
            <ErpField label="Nombre del cargo" required><input minLength={2} maxLength={150} value={edicion.datos.nombre} disabled={ocupado} onChange={e => campoCargo('nombre', e.target.value)} /></ErpField>
            <ErpField label="Descripción"><textarea maxLength={500} value={edicion.datos.descripcion ?? ''} disabled={ocupado} onChange={e => campoCargo('descripcion', e.target.value || null)} /></ErpField>
          </div>}
          <ErpFormActions><button type="submit" className="erp-button erp-button-primary" disabled={ocupado}>{ocupado ? 'Guardando…' : 'Guardar cambios'}</button><button type="button" className="erp-button" disabled={ocupado} onClick={() => { setEdicion(null); setError(''); }}>Cancelar edición</button></ErpFormActions>
        </form>
      </ErpFormSection>
    </section>}
    <section className="erp-card personal-hse-card">
      <div className="erp-filter-bar workers-filters">
        <ErpField label="Estado"><select value={estado} onChange={e => setEstado(e.target.value)} disabled={ocupado}><option value="activos">Activos</option><option value="inactivos">Inactivos</option><option value="todos">Todos</option></select></ErpField>
        {tab === 'trabajadores' && <ErpField label="Filtrar por cargo"><select value={cargoFiltro} onChange={e => setCargoFiltro(e.target.value)} disabled={ocupado || !!errorCargos}><option value="">{polish ? 'Todos' : 'Todos los cargos'}</option>{cargos.map(item => <option key={item.id} value={item.id}>{item.nombre}</option>)}</select></ErpField>}
        {!polish && caps?.[tab + '.crear'] && <button type="button" className="erp-button erp-button-primary" disabled={controles || !!edicion} onClick={() => tab === 'trabajadores' ? editarTrabajador() : editarCargo()}>{tab === 'trabajadores' ? 'Nuevo trabajador' : 'Nuevo cargo'}</button>}
      </div>
      {cargando ? <ErpState kind="loading" title="Cargando personal…" /> : (tab === 'trabajadores' ? errorTrabajadores : errorCargos) ?
        <ErpState kind="error" title="No se pudo cargar el catálogo" description={tab === 'trabajadores' ? errorTrabajadores : errorCargos} onRetry={recargar} /> : tab === 'trabajadores' ?
        <ErpDataTable emptyState={polish && trabajadores.length === 0 ? <div className="masters-empty"><ErpState kind="empty" title="Aún no hay trabajadores" description={caps?.['trabajadores.crear'] ? 'Registra a tu equipo con Nuevo trabajador o carga varios registros desde Importar Excel.' : 'Aquí verás el personal de tu empresa cuando un usuario autorizado lo registre.'} /></div> : undefined} rows={trabajadores.filter(item => coincideEstado(item.activo) && (!cargoFiltro || item.cargo_id === Number(cargoFiltro)))} rowKey={item => item.id} caption="Trabajadores de la empresa" searchLabel="Buscar nombre, documento o área" searchText={item => `${item.nombre_completo} ${item.documento ?? ''} ${item.area ?? ''}`} columns={[
          { key: 'nombre', label: 'Nombre completo', render: item => item.nombre_completo, value: item => item.nombre_completo },
          { key: 'documento', label: 'Documento', render: item => item.documento ?? 'Sin documento' },
          { key: 'cargo', label: 'Cargo / área', render: item => <>{item.cargo ?? 'Sin cargo'}<small className="personal-hse-meta">{item.area ?? 'Sin área'}</small></> },
          { key: 'ingreso', label: 'Ingreso', render: item => item.fecha_ingreso ?? 'No registrado' },
          { key: 'estado', label: 'Estado', render: item => <ErpStatusBadge tone={item.activo ? 'success' : 'neutral'}>{item.activo ? 'Activo' : 'Inactivo'}</ErpStatusBadge> },
          { key: 'acciones', label: 'Acciones', render: item => caps?.['trabajadores.editar'] && <div className="personal-hse-actions"><button type="button" className="erp-button" disabled={controles || !!edicion} onClick={() => editarTrabajador(item)}>Editar</button><button type="button" className="erp-button" disabled={controles || !!edicion} onClick={() => { setError(''); setCambio({ tipo: 'trabajadores', id: item.id, nombre: item.nombre_completo, activo: !item.activo }); }}>{item.activo ? 'Desactivar' : 'Reactivar'}</button></div> },
        ]} /> : <ErpDataTable rows={cargos.filter(item => coincideEstado(item.activo))} rowKey={item => item.id} caption="Cargos de la empresa" searchText={item => `${item.nombre} ${item.descripcion ?? ''}`} columns={[
          { key: 'nombre', label: 'Cargo', render: item => <>{item.nombre}<small className="personal-hse-meta">{item.descripcion}</small></>, value: item => item.nombre },
          { key: 'personal', label: 'Trabajadores activos', render: item => item.total_trabajadores_activos, value: item => item.total_trabajadores_activos },
          { key: 'matrices', label: 'Matrices activas', render: item => item.total_matrices_activas },
          { key: 'estado', label: 'Estado', render: item => <ErpStatusBadge tone={item.activo ? 'success' : 'neutral'}>{item.activo ? 'Activo' : 'Inactivo'}</ErpStatusBadge> },
          { key: 'acciones', label: 'Acciones', render: item => caps?.['cargos.editar'] && <div className="personal-hse-actions"><button type="button" className="erp-button" disabled={controles || !!edicion} onClick={() => editarCargo(item)}>Editar</button><button type="button" className="erp-button" disabled={controles || !!edicion} onClick={() => { setError(''); setCambio({ tipo: 'cargos', id: item.id, nombre: item.nombre, activo: !item.activo }); }}>{item.activo ? 'Desactivar' : 'Reactivar'}</button></div> },
        ]} />}
    </section>
    {!polish && tab === 'trabajadores' && caps?.['trabajadores.crear'] && <ImportarTrabajadores onDone={recargar} />}
    <ErpConfirmationDialog open={!!cambio} title={cambio?.activo ? 'Reactivar registro' : 'Desactivar registro'} busy={ocupado} destructive={!cambio?.activo} confirmLabel={cambio?.activo ? 'Reactivar' : 'Desactivar'} onCancel={() => { setCambio(null); setError(''); }} onConfirm={() => void confirmarEstado()}>
      <p>{cambio?.nombre}. {cambio?.activo ? 'El registro volverá a estar disponible para las operaciones autorizadas.' : 'Se conservará su historial. El servidor comprobará las dependencias antes de desactivarlo.'}</p>
      {error && <p role="alert">{error}</p>}
    </ErpConfirmationDialog>
  </div>;
}
