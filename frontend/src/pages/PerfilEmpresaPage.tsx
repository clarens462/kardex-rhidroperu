import { useEffect, useRef, useState } from 'react';
import axios from 'axios';
import { Link } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { mensajeApi } from '../api/client';
import { consultarPerfilTenant, guardarPerfilTenant, subirLogoTenant, eliminarLogoTenant } from '../api/tenantPerfil';
import type { PerfilTenant, CambiosPerfilTenant } from '../api/tenantPerfil';
import { ErpFormSection, ErpField } from '../components/erp/ErpForm';
import { useErpConfirmation } from '../components/erp/useErpConfirmation';
import './PerfilEmpresaPage.css';
const camposOpcionales = ['correo_corporativo', 'telefono', 'sitio_web', 'pais', 'idioma', 'zona_horaria'] as const;
const camposFormulario = (p?: PerfilTenant) => Object.fromEntries(camposOpcionales.map(key => [key, p?.[key] ?? ''])) as Record<typeof camposOpcionales[number], string>;
const nombresPaises = new Intl.DisplayNames(['es'], { type: 'region' });

export function PerfilEmpresaPage() {
  const { usuario } = useAuth();
  return <PerfilEditor key={`${usuario?.id}:${usuario?.tenant_id}:${localStorage.getItem('kardex_access_token')}`} />;
}

function PerfilEditor() {
  const { usuario, actualizarIdentidadTenant, logoTenant: logo, refrescarLogoTenant, descartarLogoTenant } = useAuth();
  const [token] = useState(() => localStorage.getItem('kardex_access_token') ?? '');
  const [perfil, setPerfil] = useState<PerfilTenant | null>(null);
  const [nombre, setNombre] = useState('');
  const [campos, setCampos] = useState(() => camposFormulario());
  const [archivo, setArchivo] = useState<File | null>(null);
  const [preview, setPreview] = useState('');
  const [operacionLogo, setOperacionLogo] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [logoError, setLogoError] = useState('');
  const [success, setSuccess] = useState('');
  const [conflict, setConflict] = useState(false);
  const [reload, setReload] = useState(0);
  const controller = useRef<AbortController | null>(null);
  const busy = useRef(false);
  const confirmation = useErpConfirmation();
  const vigente = () => !!controller.current && !controller.current.signal.aborted && localStorage.getItem('kardex_access_token') === token;
  const aceptar = (p: PerfilTenant, conservarEdicion = false) => {
    if (!vigente() || p.tenant_id !== usuario?.tenant_id) return;
    setPerfil(p);
    if (!conservarEdicion) { setNombre(p.nombre); setCampos(camposFormulario(p)); }
    actualizarIdentidadTenant(p.tenant_id, p.nombre, token);
  };

  useEffect(() => {
    const abort = new AbortController(); controller.current = abort;
    setLoading(true); setError(''); setConflict(false); setArchivo(null); setPerfil(null); setSuccess('');
    void consultarPerfilTenant(abort.signal).then(p => {
      if (abort.signal.aborted || localStorage.getItem('kardex_access_token') !== token) return;
      if (p.tenant_id !== usuario?.tenant_id) throw new Error('Contexto empresarial no válido.');
      setPerfil(p); setNombre(p.nombre); setCampos(camposFormulario(p));
      actualizarIdentidadTenant(p.tenant_id, p.nombre, token);
    }).catch(e => {
      if (!abort.signal.aborted) setError(mensajePerfil(e));
    }).finally(() => { if (!abort.signal.aborted) setLoading(false); });
    return () => abort.abort();
  }, [reload, token, usuario?.tenant_id, actualizarIdentidadTenant]);

  useEffect(() => {
    if (!archivo) { setPreview(''); return; }
    const url = URL.createObjectURL(archivo); setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [archivo]);

  async function guardar(tipo: 'nombre' | 'subir' | 'quitar') {
    if (busy.current || !perfil?.puede_editar || conflict || !vigente()) return;
    busy.current = true; setSaving(true); setError(''); setSuccess('');
    try {
      if (tipo !== 'nombre' && !await confirmation.request({
        title: tipo === 'quitar' ? 'Eliminar logotipo' : perfil.tiene_logo ? 'Reemplazar logotipo' : 'Subir logotipo',
        body: tipo === 'quitar' ? 'Se retirará el logo de tu espacio empresarial.' : 'Se actualizará el logo de tu espacio empresarial.',
        destructive: tipo === 'quitar', confirmLabel: 'Confirmar',
      })) return;
      if (!vigente()) return;
      if (tipo !== 'nombre') setOperacionLogo(tipo === 'subir' ? 'Guardando logotipo…' : 'Eliminando logotipo…');
      const signal = controller.current!.signal;
      const result = tipo === 'nombre' ? await guardarPerfilTenant(cambios, perfil.version, signal)
        : tipo === 'quitar' ? await eliminarLogoTenant(perfil.version, signal)
          : archivo ? await subirLogoTenant(archivo, perfil.version, signal) : null;
      if (!vigente() || !result) return;
      aceptar(result, tipo !== 'nombre'); if (tipo !== 'nombre') { setArchivo(null); setLogoError(''); refrescarLogoTenant(result.tenant_id, token, result.tiene_logo); }
      setSuccess('Perfil empresarial actualizado.');
    } catch (e) {
      if (!vigente()) return;
      setError(mensajePerfil(e));
      if (axios.isAxiosError(e) && e.response?.status === 409) setConflict(true);
    } finally {
      busy.current = false; if (vigente()) setSaving(false);
      if (vigente()) setOperacionLogo('');
    }
  }

  const editable = !!perfil?.puede_editar && !saving && !conflict;
  const ampliado = !!perfil?.opciones;
  const cambios: CambiosPerfilTenant = {};
  if (perfil && nombre.trim() !== perfil.nombre) cambios.nombre = nombre;
  if (ampliado) for (const key of camposOpcionales) {
    const valor = campos[key].trim() || null;
    if (valor !== (perfil?.[key] ?? null)) cambios[key] = valor;
  }
  const hayCambios = Object.keys(cambios).length > 0;
  const cambiarCampo = (key: typeof camposOpcionales[number], valor: string) => setCampos(actual => ({ ...actual, [key]: valor }));
  return <div className="tenant-profile">
    <header className="tenant-profile-header"><span>ADMINISTRACIÓN</span><h1>Perfil empresarial</h1><p>La identidad de tu espacio en Kardex ERP. La empresa emisora tiene su propio perfil legal.</p></header>
    {loading && <p role="status">Cargando perfil empresarial…</p>}
    {error && <div className="tenant-profile-error" role="alert">{error}</div>}
    {success && <p className="tenant-profile-notice" role="status">{success}</p>}
    {!loading && (!perfil || conflict) && <button className="erp-button" onClick={() => setReload(n => n + 1)}>Recargar perfil</button>}
    {perfil && !loading && <>
      {!perfil.puede_editar && <p className="tenant-profile-notice">Solo lectura. Tu cuenta no tiene permiso para editar el perfil empresarial.</p>}
      <div className="tenant-profile-grid"><form onSubmit={e => { e.preventDefault(); void guardar('nombre'); }}>
        <ErpFormSection title="Identidad visual" description="Nombre y logotipo de tu organización; no sustituyen al emisor de los documentos.">
          <ErpField label="Nombre empresarial" required><input name="nombre-empresarial" value={nombre} minLength={2} maxLength={150} required readOnly={!editable} onChange={e => setNombre(e.target.value)} /></ErpField>
        </ErpFormSection>
        {ampliado ? <>
          <ErpFormSection title="Información de contacto" description="Datos opcionales para contactar con tu organización.">
            <div className="tenant-profile-fields">
              <ErpField label="Correo corporativo"><input name="correo_corporativo" type="email" autoComplete="email" maxLength={254} value={campos.correo_corporativo} readOnly={!editable} onChange={e => cambiarCampo('correo_corporativo', e.target.value)} /></ErpField>
              <ErpField label="Teléfono"><input name="telefono" type="tel" autoComplete="tel" maxLength={50} value={campos.telefono} readOnly={!editable} onChange={e => cambiarCampo('telefono', e.target.value)} /></ErpField>
              <div className="tenant-profile-wide"><ErpField label="Sitio web"><input name="sitio_web" type="url" autoComplete="url" placeholder="https://" pattern="https://.*" maxLength={2048} value={campos.sitio_web} readOnly={!editable} onChange={e => cambiarCampo('sitio_web', e.target.value)} /></ErpField></div>
            </div>
          </ErpFormSection>
          <ErpFormSection title="Preferencias generales" description="Información de tu organización. No cambia registros anteriores ni formatos documentales.">
            <div className="tenant-profile-fields">
              <ErpField label="País"><select name="pais" value={campos.pais} disabled={!editable} onChange={e => cambiarCampo('pais', e.target.value)}><option value="">Sin especificar</option>{perfil.opciones?.paises.map(p => <option key={p.codigo} value={p.codigo}>{nombresPaises.of(p.codigo) ?? p.nombre}</option>)}</select></ErpField>
              <ErpField label="Idioma"><select name="idioma" value={campos.idioma} disabled={!editable} onChange={e => cambiarCampo('idioma', e.target.value)}><option value="">Sin especificar</option>{perfil.opciones?.idiomas.map(p => <option key={p.codigo} value={p.codigo}>{p.nombre}</option>)}</select></ErpField>
              <div className="tenant-profile-wide"><ErpField label="Zona horaria"><input name="zona_horaria" list="tenant-timezones" maxLength={64} value={campos.zona_horaria} readOnly={!editable} onChange={e => cambiarCampo('zona_horaria', e.target.value)} /><datalist id="tenant-timezones">{perfil.opciones?.zonas_horarias.map(zone => <option key={zone} value={zone} />)}</datalist></ErpField></div>
            </div><p className="tenant-profile-field-help">Campos opcionales. La interfaz actual está disponible en español.</p>
          </ErpFormSection>
        </> : <p className="tenant-profile-field-help">Información de contacto y preferencias aún no disponible en este entorno.</p>}
        <div className="tenant-profile-actions"><span>{saving ? 'Guardando tus cambios…' : hayCambios ? 'Tienes cambios sin guardar.' : 'Los cambios se aplican a tu organización.'}</span><button type="submit" className="erp-button erp-button-primary" disabled={!editable || nombre.trim().length < 2 || !hayCambios}>{saving ? 'Guardando…' : 'Guardar cambios'}</button></div>
        <section className="tenant-profile-companies" aria-label="Empresas gestionadas"><h2>Empresas gestionadas</h2><p>Los datos legales y operativos de cada empresa se administran por separado del perfil de tu organización.</p><Link to="/maestros/empresas">Consultar empresas gestionadas</Link></section>
      </form><aside className="tenant-profile-preview" aria-label="Vista previa del cliente">
        <span className="tenant-profile-label">VISTA PREVIA DEL CLIENTE</span>
        <div className="tenant-profile-logo">{preview || logo ? <img src={preview || logo} alt={`Logotipo de ${perfil.nombre}`} onError={() => { if (!preview) descartarLogoTenant(); setLogoError('No se pudo visualizar la imagen. Selecciona una imagen válida.'); }} /> : <span aria-label="Sin logotipo">{perfil.nombre.slice(0, 2).toUpperCase() || '·'}</span>}</div>
        <h2>{nombre || perfil.nombre}</h2><p>Cliente de Kardex ERP</p><hr />
        <div className="tenant-profile-file"><label className="tenant-profile-picker"><span>{perfil.tiene_logo ? 'Seleccionar otra imagen' : 'Seleccionar imagen'}</span><input aria-label={perfil.tiene_logo ? 'Seleccionar otra imagen' : 'Seleccionar imagen'} aria-describedby="tenant-logo-help tenant-logo-selection" type="file" accept="image/png,image/jpeg,image/webp" disabled={!editable} onChange={e => {
          const file = e.target.files?.[0]; e.target.value = '';
          if (!file) return;
          if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type) || !file.size || file.size > 2 * 1024 * 1024) {
            setLogoError('Selecciona una imagen PNG, JPG o WebP de hasta 2 MiB.'); return;
          }
          setLogoError(''); setArchivo(file); setSuccess('');
        }} /></label><span id="tenant-logo-selection" className="tenant-profile-filename">{archivo?.name ?? (perfil.tiene_logo ? 'Logotipo guardado' : 'Ninguna imagen seleccionada')}</span></div>
        <p id="tenant-logo-help">PNG, JPG o WebP · hasta 2 MiB.</p>
        {archivo && <p className="tenant-profile-selection-note">{perfil.tiene_logo ? 'Vista previa local. El logotipo guardado seguirá activo hasta confirmar el reemplazo.' : 'Vista previa local. Guarda el logotipo para aplicarlo a tu empresa.'}</p>}
        {logoError && <p role="alert" className="tenant-profile-error">{logoError}</p>}
        <div className="tenant-profile-logo-actions" aria-busy={!!operacionLogo}><button className="erp-button erp-button-primary" disabled={!editable || !archivo} onClick={() => void guardar('subir')}>{operacionLogo || (perfil.tiene_logo ? 'Reemplazar logotipo' : 'Guardar logotipo')}</button>
          {archivo && <button className="erp-button" disabled={saving} onClick={() => setArchivo(null)}>Descartar selección</button>}
        </div>
        {operacionLogo && <p role="status">{operacionLogo}</p>}
        {perfil.tiene_logo && <div className="tenant-profile-logo-danger"><button className="erp-button" disabled={!editable} onClick={() => void guardar('quitar')}>Eliminar logotipo</button><p>Se volverán a mostrar las iniciales de tu empresa.</p></div>}
      </aside></div></>}
    {confirmation.dialog}
  </div>;
}

function mensajePerfil(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const status = error.response?.status;
    if (status === 401) return 'La sesión ha caducado. Vuelve a iniciar sesión.';
    if (status === 403) return 'Tu cuenta no tiene permiso para esta operación.';
    if (status === 404) return 'El perfil o el logotipo no está disponible.';
    if (status === 409) return 'Otra sesión modificó el perfil. Recarga antes de guardar nuevamente.';
    if (status === 422) return mensajeApi(error, 'Revisa el nombre o selecciona una imagen válida.');
  }
  return mensajeApi(error, 'No se pudo cargar o guardar el perfil empresarial. Intenta nuevamente.');
}
