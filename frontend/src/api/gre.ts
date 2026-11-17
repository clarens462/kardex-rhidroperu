import { api } from './client';
import { compartirLectura } from './lecturasSesion';
import type { Ubicacion } from './ubigeo';

export interface Codigo { codigo: string; nombre: string }
export interface CatalogosGre {
  estado: string;
  motivos: (Codigo & { destinos: DestinoGre[]; requiere_descripcion: boolean })[];
  modalidades: Codigo[]; documentos: Codigo[]; unidades_peso: Codigo[];
  motivo_propuesto: Record<DestinoGre, string>;
}
export type DestinoGre = 'PROYECTO' | 'ALMACEN' | 'TERCERO';
export interface Conductor { id: number; tipo_documento: string; numero_documento: string; nombres: string; apellidos: string; licencia: string; activo: boolean }
export interface Vehiculo { id: number; placa: string; descripcion: string | null; conductor_habitual_id: number | null; activo: boolean }
export interface SerieGre { id: number; empresa_id: number; serie: string; ultimo_correlativo: number }
export interface PuntoGre { fuente: string; direccion: string; ubigeo: string; ubicacion: Ubicacion | null; codigo?: string; nombre?: string; heredada_de?: number | null; codigo_establecimiento?: string | null }
export interface GuiaGre {
  id: number; estado: string; numero: string | null; destino_tipo: DestinoGre; clave_idempotencia: string;
  partida: PuntoGre; llegada: PuntoGre; destinatario: { nombre: string; numero_documento?: string; fuente: string; remitente?: { empresa_id: number; nombre: string; ruc: string | null } };
  entrega?: { detalles: { producto_id: number; cantidad: number | string }[] };
  transporte: { modalidad: string; vehiculo?: { placa: string }; conductor?: { nombres: string; apellidos: string; licencia: string }; transportista?: { ruc: string; razon_social: string } };
  motivo: string; modalidad: string; movimiento_id: number | null; bloqueos_emision: string[]; fecha_inicio_traslado?: string;
  descripcion_motivo?: string | null; peso_bruto?: number | string | null; unidad_peso?: string | null; traslado?: { documento: string; salida: string; revision: 'HISTORICA' | 'ENVIO' | null; envio_retenido: boolean } | null;
}
export interface GrePreparar {
  clave_idempotencia: string; empresa_id: number; destino_tipo: DestinoGre; destino_almacen_id?: number | null;
  entrega: { fecha: string; proyecto_id?: number | null; observacion: string | null; detalles: { producto_id: number; cantidad: number }[] };
  tercero?: { tipo_documento: string; numero_documento: string; razon_social: string; direccion: string; ubigeo: string | null } | null;
  motivo: string; descripcion_motivo?: string | null; modalidad: string; vehiculo_id?: number | null; conductor_id?: number | null;
  transportista?: { ruc: string; razon_social: string } | null; fecha_inicio_traslado: string; peso_bruto: string; unidad_peso: string;
}

export type CapacidadesGre = Record<'gre.ver' | 'gre.preparar' | 'transporte.ver' | 'transporte.gestionar', boolean>;

const base = '/api/gre';
export const capacidadesGre = (): Promise<CapacidadesGre> => compartirLectura(base + '/capacidades', async () => (await api.get(base + '/capacidades')).data);
export const catalogosGre = (): Promise<CatalogosGre> => compartirLectura(base + '/catalogos', async () => (await api.get(base + '/catalogos')).data);
export const transporteGre = async (): Promise<{ conductores: Conductor[]; vehiculos: Vehiculo[] }> => (await api.get(base + '/transporte')).data;
export const seriesGre = async (): Promise<SerieGre[]> => (await api.get(base + '/series')).data;
export const prepararGuia = async (datos: GrePreparar): Promise<GuiaGre> => (await api.post(base + '/guias', datos)).data;
export const validarGuia = async (id: number): Promise<GuiaGre> => (await api.post(`${base}/guias/${id}/validar`)).data;
export const reservarCorrelativo = async (id: number, serie_id: number): Promise<GuiaGre> => (await api.post(`${base}/guias/${id}/reservar-correlativo`, { serie_id })).data;
export const guardarConductor = async (datos: Omit<Conductor, 'id'>, id?: number): Promise<Conductor> => (await (id ? api.put(`${base}/conductores/${id}`, datos) : api.post(base + '/conductores', datos))).data;
export const guardarVehiculo = async (datos: Omit<Vehiculo, 'id'>, id?: number): Promise<Vehiculo> => (await (id ? api.put(`${base}/vehiculos/${id}`, datos) : api.post(base + '/vehiculos', datos))).data;
export interface EventoEnvioGre { tipo: string; estado: string; version: number; en: string }
/** Derived only from persisted columns (gre5e/resultado.py). valido_sunat is true only for a policy-verified official CDR. */
export interface ResultadoEnvioGre {
  etapa: string; fuente: 'SIMULACION' | 'SUNAT' | null; valido_sunat: boolean; codigo_cdr: string | null; codigos: string[]; tiene_cdr: boolean;
}
/** DEMO server only (KARDEX_GRE_MODO=DEMO), simulated rows only. Never a tax document. */
export interface DemoEnvioGre {
  simulador: boolean; escenarios: string[]; validez_tributaria: false;
  verificacion_cdr: { firma_verificada: boolean; estado: string; motivo: string; codigo?: string | null; autoridad: string; validez_tributaria: false } | null;
}
export interface EnvioGre {
  resultado?: ResultadoEnvioGre; demo?: DemoEnvioGre;
  envio_id?: string; estado: 'SIN_PREPARAR' | 'PREPARADA' | 'PENDIENTE_ENVIO' | string; version?: number; intentos?: number; hash_xml?: string; hash_zip?: string;
  ticket: string | null; simulado: boolean; aceptacion_sunat: boolean; cdr_confiable: boolean; creado_en?: string; actualizado_en?: string; historial: EventoEnvioGre[];
}
export interface ErrorValidacionGre { codigo: string; descripcion: string; ruta?: string; fuente?: string }
/** Offline only: XML, local validation and a PENDIENTE_ENVIO record. Never transmits to SUNAT. */
export const cancelarGuia = async (id: number, motivo: string): Promise<GuiaGre> => (await api.post(`${base}/guias/${id}/cancelar`, { motivo })).data;
export const prepararEnvio = async (id: number, operacion_id: string): Promise<EnvioGre> => (await api.post(`${base}/guias/${id}/preparar-envio`, { operacion_id })).data;
export const estadoEnvio = async (id: number): Promise<EnvioGre> => (await api.get(`${base}/guias/${id}/envio`)).data;
export const descargarXmlEnvio = async (id: number): Promise<Blob> => (await api.get<Blob>(`${base}/guias/${id}/envio/xml`, { responseType: 'blob' })).data;
export const descargarCdrEnvio = async (id: number): Promise<Blob> => (await api.get<Blob>(`${base}/guias/${id}/envio/cdr`, { responseType: 'blob' })).data;
/** DEMO only: one simulated send (pending) or poll (with ticket) against the local simulator; the server answers 404 elsewhere. */
export const simularEnvio = async (id: number, escenario: string): Promise<EnvioGre> => (await api.post(`${base}/guias/${id}/envio/simular`, { escenario })).data;
export interface GuiaListado {
  id: number; numero: string | null; estado: string; estado_nombre: string; oficial: boolean; estado_guia: string; estado_envio: string | null;
  empresa_id: number; empresa: string; destino_tipo: string; destinatario: string | null; fecha_inicio_traslado: string; proyecto_id: number | null; modalidad: string; creado_en: string;
}
export interface ListadoGuias { items: GuiaListado[]; total: number; pagina: number; limite: number }
export interface FiltrosGuias { buscar?: string; estado?: string; fecha_desde?: string; fecha_hasta?: string; empresa_id?: number; proyecto_id?: number; pagina?: number; limite?: number }
export const listarGuias = async (filtros: FiltrosGuias): Promise<ListadoGuias> => (await api.get(base + '/guias', { params: filtros })).data;
export const obtenerGuia = async (id: number): Promise<GuiaGre> => (await api.get(`${base}/guias/${id}`)).data;
