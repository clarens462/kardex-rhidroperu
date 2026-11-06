import { useEffect, useRef, useState } from 'react';
import { isAxiosError } from 'axios';
import { Link } from 'react-router-dom';
import { capacidadesEmpresas, estadoEmpresa, guardarEmpresa, listarEmpresas } from '../api/empresasGestionadas';
import type { CapacidadesEmpresas, EmpresaDatos, EmpresaGestionada } from '../api/empresasGestionadas';
import { mensajeApi } from '../api/client';
import { ErpDataTable } from '../components/erp/ErpDataTable';
import type { ErpColumn } from '../components/erp/ErpDataTable';
import { ErpField } from '../components/erp/ErpForm';
import { ErpConfirmationDialog, ErpPageHeader, ErpState, ErpStatusBadge } from '../components/erp/ErpFeedback';
import { useErpConfirmation } from '../components/erp/useErpConfirmation';
import '../components/ProyectosModal.css';
import './MaestrosEmpresasPage.css';

const vacio: EmpresaDatos = { nombre: '', codigo: null, tipo: 'VINCULADA', ruc: null };
type Campo = 'nombre' | 'codigo' | 'ruc' | 'tipo';
type Errores = Partial<Record<Campo, string>>;
const campos: Campo[] = ['nombre', 'codigo', 'tipo', 'ruc'];
const datosEmpresa = (p: EmpresaGestionada): EmpresaDatos => ({ razon_social: p.razon_social ?? null, domicilio_fiscal: p.domicilio_fiscal ?? null, direccion_documentos: p.direccion_documentos ?? null, nombre: p.nombre, codigo: p.codigo, tipo: p.tipo, ruc: p.ruc, esperado_actualizado_en: p.actualizado_en });
const firma = (p: EmpresaDatos) => JSON.stringify([p.nombre, p.codigo || '', p.tipo, p.ruc || '', p.razon_social || '', p.domicilio_fiscal || '', p.direccion_documentos || '']);

// Feedback only: the existing API remains authoritative for validity/uniqueness.
function errorCampo(campo: Campo, datos: EmpresaDatos): string | undefined {
  if (campo === 'nombre' && (datos.nombre.trim().length < 2 || datos.nombre.length > 200)) return 'Escribe un nombre de 2 a 200 caracteres.';
  if (campo === 'codigo' && (datos.codigo?.length ?? 0) > 50) return 'El código admite hasta 50 caracteres.';
  if (campo === 'ruc' && datos.ruc) {
    if (!/^(10|15|16|17|20)[0-9]{9}$/.test(datos.ruc)) return 'Escribe un RUC de 11 dígitos con prefijo 10, 15, 16, 17 o 20.';
    const pesos = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2];
    const resto = pesos.reduce((suma, peso, i) => suma + Number(datos.ruc![i]) * peso, 0) % 11;
    if (Number(datos.ruc[10]) !== (11 - resto) % 10) return 'El dígito verificador del RUC no coincide. Revisa el número.';
  }
}

export function MaestrosEmpresasPage() {
  const [lista, setLista] = useState<EmpresaGestionada[]>([]);
  const [caps, setCaps] = useState<CapacidadesEmpresas | null>(null);
  const [form, setForm] = useState<EmpresaDatos | null>(null), [id, setId] = useState<number>();
  const [loading, setLoading] = useState(true), [busy, setBusy] = useState(false);
  const [error, setError] = useState(''), [aviso, setAviso] = useState(''), [version, setVersion] = useState(0);
  const [errores, setErrores] = useState<Errores>({}), [errorForm, setErrorForm] = useState('');
  const [conflicto, setConflicto] = useState(false), [descartar, setDescartar] = useState(false), [nota, setNota] = useState('');
  const [inicial, setInicial] = useState('');
  const lock = useRef(false), formulario = useRef<HTMLFormElement>(null), resumen = useRef<HTMLDivElement>(null);
  const { request, dialog } = useErpConfirmation();
  const abierto = !!form, sucio = !!form && firma(form) !== inicial;

  useEffect(() => { let active = true;
    void Promise.all([listarEmpresas(), capacidadesEmpresas()]).then(([rows, access]) => {
      if (active) { setLista(rows); setCaps(access); }
    }).catch(e => { if (active) setError(mensajeApi(e)); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [version]);
  useEffect(() => {
    if (abierto) {
      if (descartar) document.querySelector<HTMLButtonElement>('.empresas-editor .erp-dialog-actions button')?.focus();
      else formulario.current?.querySelector<HTMLInputElement>('input')?.focus();
    }
  }, [abierto, descartar]);
  useEffect(() => {
    if (!sucio) return;
    const proteger = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ''; };
    window.addEventListener('beforeunload', proteger);
    return () => window.removeEventListener('beforeunload', proteger);
  }, [sucio]);

  function abrir(p?: EmpresaGestionada) {
    if (lock.current || (p ? !caps?.editar : !caps?.crear)) return;
    const datos = p ? datosEmpresa(p) : { ...vacio };
    setInicial(firma(datos)); setId(p?.id); setForm(datos);
    setErrores({}); setErrorForm(''); setConflicto(false); setDescartar(false); setNota(''); setAviso('');
  }
  function cerrar() {
    if (lock.current) return;
    if (descartar) { setDescartar(false); return; }
    if (sucio) setDescartar(true);
    else setForm(null);
  }
  function actualizar(campo: Campo, valor: string) {
    if (!form) return;
    setForm({ ...form, [campo]: valor || (campo === 'nombre' ? '' : null) });
    setErrores(prev => ({ ...prev, [campo]: undefined })); setNota('');
  }
  const enfocarError = () => requestAnimationFrame(() => {
    const campo = formulario.current?.querySelector<HTMLElement>('[aria-invalid="true"]');
    (campo ?? resumen.current)?.focus();
  });

  async function guardar() {
    if (lock.current || !form || conflicto || (id ? !caps?.editar : !caps?.crear)) return;
    const validacion: Errores = {};
    for (const campo of campos) { const mensaje = errorCampo(campo, form); if (mensaje) validacion[campo] = mensaje; }
    setErrores(validacion); setErrorForm(''); setNota('');
    if (Object.keys(validacion).length) { enfocarError(); return; }
    lock.current = true; setBusy(true);
    try {
      const row = await guardarEmpresa(form, id);
      setLista(prev => prev.some(p => p.id === row.id) ? prev.map(p => p.id === row.id ? row : p) : [...prev, row]);
      setForm(null); setId(undefined); setAviso('Empresa guardada correctamente.');
    } catch (e) {
      const mensaje = mensajeApi(e);
      const detail: unknown = isAxiosError(e) ? e.response?.data?.detail : undefined;
      const deCampo: Errores = {};
      if (Array.isArray(detail)) for (const item of detail) {
        const campo = item?.loc?.at(-1);
        if (campos.includes(campo) && typeof item.msg === 'string') deCampo[campo as Campo] = item.msg;
      }
      if (!Object.keys(deCampo).length && /ruc/i.test(mensaje) && isAxiosError(e) && [409, 422].includes(e.response?.status ?? 0)) deCampo.ruc = mensaje;
      setErrores(deCampo);
      const desactualizada = isAxiosError(e) && e.response?.status === 409 && /otra sesi[oó]n|versi[oó]n|recarga/i.test(mensaje);
      setConflicto(desactualizada);
      setErrorForm(desactualizada ? 'Otra sesión modificó esta empresa. Tus cambios no se guardaron. Carga la versión actual y revísala antes de volver a editar.' : Object.keys(deCampo).length ? '' : mensaje);
      enfocarError();
    } finally { lock.current = false; setBusy(false); }
  }
  async function recargarEmpresa() {
    if (lock.current || !id) return;
    lock.current = true; setBusy(true);
    try {
      const rows = await listarEmpresas(), row = rows.find(p => p.id === id);
      if (!row) { setErrorForm('La empresa ya no está disponible para tu cuenta. Cierra el formulario y actualiza la lista.'); return; }
      const datos = datosEmpresa(row); setInicial(firma(datos));
      setLista(rows); setForm(datos); setConflicto(false); setErrores({}); setErrorForm('');
      setNota('Versión actual cargada. Revisa los datos antes de guardar.');
      requestAnimationFrame(() => formulario.current?.querySelector<HTMLInputElement>('input')?.focus());
    } catch (e) { setErrorForm(mensajeApi(e)); } finally { lock.current = false; setBusy(false); }
  }
  async function cambiarEstado(empresa: EmpresaGestionada) {
    if (lock.current || !caps?.cambiar_estado) return;
    lock.current = true; setBusy(true); setError(''); setAviso('');
    try {
      const acepta = await request({ title: 'Cambiar estado de empresa', confirmLabel: 'Confirmar empresa', destructive: empresa.activo,
        body: <><p>{empresa.nombre}</p><p>Estado: {empresa.activo ? 'INACTIVO' : 'ACTIVO'}</p><p>Esta empresa se administra dentro de tu tenant. No concede acceso a obras.</p></> });
      if (!acepta) return;
      const row = await estadoEmpresa(empresa.id, !empresa.activo);
      setLista(prev => prev.map(p => p.id === row.id ? row : p)); setAviso('Estado de empresa actualizado.');
    } catch (e) { setError(mensajeApi(e)); } finally { lock.current = false; setBusy(false); }
  }
  const columns: ErpColumn<EmpresaGestionada>[] = [
    { key: 'nombre', label: 'Empresa gestionada', value: p => p.nombre, render: p => p.nombre },
    { key: 'codigo', label: 'Código', value: p => p.codigo || '—', render: p => p.codigo || '—' },
    { key: 'ruc', label: 'RUC', value: p => p.ruc || '—', render: p => p.ruc || '—' },
    { key: 'tipo', label: 'Condición', value: p => p.tipo, render: p => p.tipo },
    { key: 'estado', label: 'Estado', value: p => p.activo ? 'ACTIVO' : 'INACTIVO', render: p => <ErpStatusBadge tone={p.activo ? 'success' : 'neutral'}>{p.activo ? 'ACTIVO' : 'INACTIVO'}</ErpStatusBadge> },
  ];
  if (caps?.editar || caps?.cambiar_estado) columns.push({ key: 'acciones', label: 'Acciones', render: p => <div className="proyectos-acciones">
    {caps.editar && <button className="erp-button" aria-label={`Editar ${p.nombre}`} disabled={busy} onClick={() => abrir(p)}>Editar</button>}
    {caps.cambiar_estado && <button className="erp-button" disabled={busy} onClick={() => void cambiarEstado(p)}>{p.activo ? 'Inactivar empresa' : 'Activar empresa'}</button>}
  </div> });
  return <div className="erp-page"><ErpPageHeader title="Empresas gestionadas" module="Maestros" description="Empresas principales y vinculadas administradas dentro de tu tenant." />
    {dialog}
    <ErpConfirmationDialog open={abierto} title={id ? 'Editar empresa' : 'Nueva empresa'} className="empresas-editor" describeBody={false} trapFocus
      busy={busy} busyLabel="Guardando…" closeLabel="Cerrar formulario de empresa" destructive={descartar}
      confirmLabel={descartar ? 'Descartar cambios' : 'Guardar cambios'} cancelLabel={descartar ? 'Seguir editando' : 'Cancelar'}
      confirmDisabled={!descartar && (conflicto || !sucio)} onCancel={cerrar}
      onConfirm={() => { if (descartar) { setDescartar(false); setForm(null); } else formulario.current?.requestSubmit(); }}>
      {descartar && <div role="alert"><p><strong>Tienes cambios sin guardar.</strong></p><p>Si cierras el formulario, perderás estos cambios.</p></div>}
      <form ref={formulario} hidden={descartar} noValidate aria-busy={busy} onSubmit={e => { e.preventDefault(); void guardar(); }}>
        {errorForm && <div ref={resumen} tabIndex={-1} className="empresas-form-error" role="alert"><p>{errorForm}</p>
          {conflicto && <><p>Al cargarla se reemplazarán los cambios de este formulario.</p><button type="button" className="erp-button" disabled={busy} onClick={() => void recargarEmpresa()}>Cargar versión actual</button></>}
        </div>}
        {nota && <p role="status">{nota}</p>}
        {form && <>
          <fieldset disabled={busy} className="empresas-fields"><legend>Datos de la empresa</legend>
            <div className="empresas-fields-grid">
              <ErpField label="Nombre de empresa" required error={errores.nombre} className="empresas-field-wide"><input name="nombre" required minLength={2} maxLength={200} value={form.nombre} onChange={e => actualizar('nombre', e.target.value)} onBlur={() => setErrores(prev => ({ ...prev, nombre: form.nombre ? errorCampo('nombre', form) : undefined }))} /></ErpField>
              <ErpField label="Código" error={errores.codigo} hint="Opcional"><input name="codigo" maxLength={50} value={form.codigo || ''} onChange={e => actualizar('codigo', e.target.value)} /></ErpField>
              <ErpField label="Condición" required error={errores.tipo}><select name="tipo" value={form.tipo} onChange={e => actualizar('tipo', e.target.value)}><option value="PRINCIPAL">Principal</option><option value="VINCULADA">Vinculada</option></select></ErpField>
            </div>
          </fieldset>
          <fieldset disabled={busy} className="empresas-fields"><legend>Identificación tributaria</legend>
            <ErpField label="RUC" error={errores.ruc} hint="Opcional. Ingresa los 11 dígitos; puedes dejarlo vacío si aún no está registrado."><input name="ruc" inputMode="numeric" maxLength={11} value={form.ruc || ''} onChange={e => actualizar('ruc', e.target.value)} onBlur={() => setErrores(prev => ({ ...prev, ruc: errorCampo('ruc', form) }))} /></ErpField>
            {form.tipo === 'PRINCIPAL' && <>
              <ErpField label="Razón social para documentos" hint="Aparece en órdenes de compra. Si la dejas vacía, se usa el nombre."><input name="razon_social" maxLength={250} value={form.razon_social || ''} onChange={e => setForm({ ...form, razon_social: e.target.value || null })} /></ErpField>
              <ErpField label="Domicilio fiscal" hint="Necesario para generar órdenes de compra."><input name="domicilio_fiscal" maxLength={300} value={form.domicilio_fiscal || ''} onChange={e => setForm({ ...form, domicilio_fiscal: e.target.value || null })} /></ErpField>
              <ErpField label="Dirección para documentos" hint="Dónde recibes facturas y documentos."><input name="direccion_documentos" maxLength={300} value={form.direccion_documentos || ''} onChange={e => setForm({ ...form, direccion_documentos: e.target.value || null })} /></ErpField>
            </>}
          </fieldset>
        </>}
      </form>
    </ErpConfirmationDialog>
    <div className="proyectos-gestor-body proyectos-pagina">
      <div className="proyectos-acciones"><Link className="erp-button" to="/maestros/proyectos">Proyectos y obras</Link>
        <button className="erp-button" disabled={busy} onClick={() => { setLoading(true); setError(''); setVersion(v => v + 1); }}>Actualizar</button>
        {caps?.crear && <button className="erp-button erp-button-primary" disabled={busy} onClick={() => abrir()}>Nueva empresa</button>}</div>
      {error && <ErpState kind="error" title="Revisa la empresa" description={error} />}{aviso && <p role="status" aria-atomic="true">{aviso}</p>}
      {loading ? <ErpState kind="loading" title="Cargando empresas…" /> : !caps ? null : lista.length === 0 ? <ErpState kind="empty" title="Todavía no hay empresas gestionadas" description="Un usuario con permisos debe preparar el catálogo antes de registrar nuevas obras." /> : <ErpDataTable rows={lista} rowKey={p => p.id} caption="Empresas del tenant" searchLabel="Buscar empresas" searchText={p => `${p.nombre} ${p.codigo || ''} ${p.ruc || ''}`} columns={columns} />}
    </div></div>;
}
