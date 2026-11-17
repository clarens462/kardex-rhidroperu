import { api } from './client';

/** Alta SUNAT GRE por empresa. El servidor nunca devuelve secretos; tenant y RUC salen de la sesión, no de la pantalla. */
const base = '/api/gre/configuracion/empresas';

export interface EmpresaGre { id: number; nombre: string; ruc: string | null; razon_social: string | null; tipo: string }
export interface RevisionGre { revision: string; estado: 'VIGENTE' | 'DISPONIBLE' | 'REVOCADA'; creada: string | null; certificado: boolean }
export interface CertificadoGre {
  titular: string; emisor: string; identificador: string | null; vigente_desde: string; vigente_hasta: string; serie: string;
  vencido: boolean; dias_restantes: number; autofirmado: boolean;
}
export interface SerieConfigurada {
  id: number; serie: string; tipo: string; tipo_nombre: string; ultimo_correlativo: number; siguiente: number; activo: boolean; numeros_usados: number; ultimo_uso: string | null;
}
export interface VerificacionGre { resultado: string | null; modo: string | null; revision: string | null; fecha: string | null }
export interface EstadoConfiguracionGre {
  modo: 'DEMO' | 'ENSAYO' | 'PRODUCCION'; puede_configurar: boolean;
  empresa: {
    organizacion: string | null; tenant_id: number; empresa_id: number; nombre: string; ruc: string | null; razon_social: string | null;
    domicilio_fiscal: string | null; tipo: string; faltantes: string[];
    puntos_de_partida: { codigo: string; nombre: string; direccion: string | null; ubigeo: string | null }[];
  };
  credenciales: { estado: 'SIN_CONFIGURAR' | 'ACTIVA' | 'REVOCADA'; revision_vigente: string | null; revisiones: RevisionGre[]; custodia: string | null; custodia_error?: string };
  certificado: CertificadoGre | null; series: SerieConfigurada[]; verificacion: VerificacionGre | null;
  emision_real: 'DESHABILITADA' | 'SOLO_VERIFICACION' | 'AUTORIZADA'; confianza_cdr: 'SIN_ANCLA_OFICIAL' | 'ANCLA_OFICIAL_REGISTRADA';
  pasos: Record<'datos_fiscales' | 'credenciales' | 'verificacion' | 'certificado' | 'serie' | 'confianza_cdr' | 'emision_real', boolean>;
}
export interface ResultadoVerificacion { resultado: string; simulado: boolean; fecha: string; revision: string; detalle: Record<string, string | number | null> }
export interface CredencialesSunat { client_id: string; client_secret: string; usuario_sol: string; clave_sol: string }

export const empresasGre = async (): Promise<EmpresaGre[]> => (await api.get(base)).data;
export const estadoGre = async (id: number): Promise<EstadoConfiguracionGre> => (await api.get(`${base}/${id}`)).data;
export const guardarCredencialesGre = async (id: number, datos: CredencialesSunat): Promise<EstadoConfiguracionGre> => (await api.post(`${base}/${id}/credenciales`, datos)).data;
export const cambiarRevisionGre = async (id: number, revision: string, accion: 'activar' | 'revocar'): Promise<EstadoConfiguracionGre> =>
  (await api.post(`${base}/${id}/credenciales/${encodeURIComponent(revision)}/${accion}`)).data;
export async function guardarCertificadoGre(id: number, archivo: File, clave: string): Promise<EstadoConfiguracionGre> {
  const datos = new FormData(); datos.append('archivo', archivo); datos.append('clave', clave);
  return (await api.post(`${base}/${id}/certificado`, datos, { headers: { 'Content-Type': 'multipart/form-data' } })).data;
}
export const crearSerieGre = async (id: number, serie: string): Promise<SerieConfigurada[]> => (await api.post(`${base}/${id}/series`, { serie })).data;
export const cambiarSerieGre = async (id: number, serieId: number, activo: boolean): Promise<SerieConfigurada[]> => (await api.patch(`${base}/${id}/series/${serieId}`, { activo })).data;
export const verificarConexionGre = async (id: number, escenario?: string): Promise<ResultadoVerificacion> =>
  (await api.post(`${base}/${id}/verificar`, { confirmo: true, ...(escenario ? { escenario } : {}) })).data;
