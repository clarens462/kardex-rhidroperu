import { api } from './client';
import type { PoliticaAprobacion } from './greSimulada';

/** UAT-007: Administración → Configuración de entregas. El servidor decide quién la ve, quién la cambia y qué política rige. */
export interface VersionPolitica {
  version: number; politica: PoliticaAprobacion; politica_texto: string; politica_anterior: PoliticaAprobacion; politica_anterior_texto: string;
  ambito: 'GENERAL' | 'ENSAYO_SINTETICO'; motivo: string; vigente_desde: string;
  establecida_por_id: number; establecida_por_nombre: string | null; responsable_id: number; responsable_nombre: string | null;
}
export interface ConfiguracionEntregas {
  politica: PoliticaAprobacion; politica_texto: string; version: number; predeterminada: boolean; registrada: VersionPolitica | null;
  inactiva_fuera_de_ensayo: boolean; ensayo_autorizado: boolean; puede_editar: boolean; pendientes_de_aprobacion: number; alcance: string;
  politicas: { codigo: PoliticaAprobacion; texto: string; descripcion: string; solo_ensayo: boolean; disponible: boolean }[];
  responsables: { id: number; nombre: string }[]; historial: VersionPolitica[];
}
export interface CambioPolitica { politica: PoliticaAprobacion; motivo: string; responsable_id: number; version_esperada: number; confirmo: true; clave_idempotencia: string }

export const consultarConfiguracionEntregas = async (signal?: AbortSignal) =>
  (await api.get<ConfiguracionEntregas>('/api/configuracion/entregas/politica-aprobacion', { signal })).data;
export const cambiarPoliticaAprobacion = async (datos: CambioPolitica) =>
  (await api.put<ConfiguracionEntregas>('/api/configuracion/entregas/politica-aprobacion', datos)).data;
