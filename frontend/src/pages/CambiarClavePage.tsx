import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { cambiarClave } from '../api/auth';
import { mensajeApi } from '../api/client';
import { ErpField, ErpFormActions, ErpFormSection } from '../components/erp/ErpForm';
import { ErpPageHeader, ErpState } from '../components/erp/ErpFeedback';

/** Cambio de la propia contraseña. Con contraseña temporal es lo único disponible hasta completarlo (el servidor lo exige). */
export function CambiarClavePage() {
  const { usuario, cargando, autenticado, establecerSesion, cerrarSesion } = useAuth();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const errorRef = useRef<HTMLDivElement>(null);
  useEffect(() => { document.title = 'Cambiar contraseña · Kardex'; }, []);
  useEffect(() => { if (error) errorRef.current?.focus(); }, [error]);
  if (cargando) return <div className="screen-center"><ErpState kind="loading" title="Validando sesión…" /></div>;
  if (!autenticado || !usuario) return <Navigate to="/login" replace />;
  const obligatorio = Boolean(usuario.debe_cambiar_clave);

  async function guardar(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (busy) return;
    const form = event.currentTarget, valores = new FormData(form);
    const actual = String(valores.get('actual') || ''), nueva = String(valores.get('nueva') || ''), repetida = String(valores.get('repetida') || '');
    if (nueva !== repetida) { setError('La nueva contraseña y su confirmación no coinciden.'); return; }
    setBusy(true); setError('');
    try {
      const sesion = await cambiarClave(actual, nueva);
      form.reset(); establecerSesion(sesion);
      navigate(sesion.usuario.rol === 'PROVEEDOR' ? '/proveedor' : '/dashboard', { replace: true });
    } catch (e) {
      setError(mensajeApi(e, 'No se pudo cambiar la contraseña.'));
    } finally { setBusy(false); }
  }

  return <main className="erp-page cambiar-clave-page" style={{ maxWidth: 560, margin: '0 auto', padding: '24px 16px' }}>
    <ErpPageHeader title="Cambiar contraseña" module="Mi cuenta"
      description={obligatorio ? 'Tu contraseña es temporal. Elige una propia para continuar; hasta entonces no puedes usar otras funciones.'
        : 'Al cambiarla se cierran tus demás sesiones abiertas.'} />
    {error && <div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="Revisa la contraseña" description={error} /></div>}
    <form onSubmit={guardar}>
      <ErpFormSection title={`Cuenta ${usuario.username}`} description="Entre 8 y 128 caracteres, distinta de la actual y sin incluir tu nombre de usuario.">
        <fieldset disabled={busy}>
          <ErpField label={obligatorio ? 'Contraseña temporal' : 'Contraseña actual'} required><input name="actual" type="password" required maxLength={128} autoComplete="current-password" /></ErpField>
          <ErpField label="Nueva contraseña" required><input name="nueva" type="password" required minLength={8} maxLength={128} autoComplete="new-password" /></ErpField>
          <ErpField label="Confirmar nueva contraseña" required><input name="repetida" type="password" required minLength={8} maxLength={128} autoComplete="new-password" /></ErpField>
        </fieldset>
        <ErpFormActions>
          <button type="submit" className="erp-button erp-button-primary" disabled={busy}>{busy ? 'Guardando…' : 'Guardar contraseña'}</button>
          {obligatorio
            ? <button type="button" className="erp-button" disabled={busy} onClick={() => { cerrarSesion(); navigate('/login', { replace: true }); }}>Salir</button>
            : <button type="button" className="erp-button" disabled={busy} onClick={() => navigate(-1)}>Cancelar</button>}
        </ErpFormActions>
      </ErpFormSection>
    </form>
  </main>;
}
