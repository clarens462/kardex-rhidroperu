import axios from "axios";
import { invalidarLecturasSesion } from './lecturasSesion';

const API_URL =
  import.meta.env.VITE_API_URL || "";

export const api = axios.create({
  baseURL: API_URL,
  headers: {
    "Content-Type": "application/json",
  },
});

/** Same JSON-error handling as private attachments, for binary document responses. */
export async function obtenerArchivoApi(ruta: string, params?: Record<string, unknown>): Promise<Blob> {
  try { return (await api.get<Blob>(ruta, { params, responseType: 'blob' })).data; }
  catch (error) {
    if (axios.isAxiosError(error) && error.response?.data instanceof Blob) {
      try { error.response.data = JSON.parse(await error.response.data.text()); } catch { /* Preserve the HTTP failure. */ }
    }
    throw error;
  }
}

/** A downloaded file whose content is not what the endpoint promises; its message is shown as is. */
export class ArchivoDescargaError extends Error {}

export function mensajeApi(error: unknown, fallback = "No se pudo completar la operación. Intenta nuevamente."): string {
  if (error instanceof ArchivoDescargaError) return error.message;
  if (!axios.isAxiosError(error)) return fallback;
  const detail: unknown = error.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map(item => {
    if (typeof item === 'object' && item !== null && 'msg' in item) return String(item.msg);
    return 'Revisa los datos ingresados.';
  }).join(' ');
  if (error.response?.status === 403) return 'Tu cuenta no tiene acceso a esta operación. Solicita la revisión de tus permisos.';
  return fallback;
}

api.interceptors.request.use((config) => {
  const token = localStorage.getItem(
    "kardex_access_token"
  );

  if (token) {
    config.headers.Authorization =
      `Bearer ${token}`;
  }

  return config;
});

api.interceptors.response.use(
  (response) => {
    if (response.config.method && response.config.method !== 'get') invalidarLecturasSesion();
    return response;
  },

  (error) => {
    const tokenActual = localStorage.getItem('kardex_access_token');
    const tokenSolicitud = error.config?.headers?.Authorization;
    // Contraseña temporal pendiente: el servidor solo admite el cambio de contraseña.
    if (error.response?.status === 403 && error.response?.data?.detail?.codigo === 'CAMBIO_DE_CLAVE_OBLIGATORIO'
        && window.location.pathname !== '/cambiar-clave') {
      window.location.href = '/cambiar-clave';
    }
    if (error.response?.status === 401 && tokenActual && tokenSolicitud === `Bearer ${tokenActual}`) {
      invalidarLecturasSesion();
      localStorage.removeItem(
        "kardex_access_token"
      );

      localStorage.removeItem(
        "kardex_usuario"
      );

      if (
        window.location.pathname !== "/login"
      ) {
        window.location.href = "/login";
      }
    }

    return Promise.reject(error);
  }
);
