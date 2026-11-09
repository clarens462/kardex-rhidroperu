import { api, obtenerArchivoApi } from './client';

/** UAT-004: GRE simulada de ensayo. El servidor decide si la instancia está autorizada; la pantalla solo refleja esa respuesta. */
export const AVISO_ENSAYO = 'Instancia de ensayo con datos sintéticos. La GRE simulada no se envía a SUNAT, no tiene validez tributaria y no autoriza un traslado real.';
export interface CapacidadGreSimulada { habilitado: boolean; puede_emitir: boolean; puede_aprobar: boolean }
export interface MotivoCatalogo { codigo: string; descripcion: string; registro: boolean; salida: boolean; bloqueo: string | null; requiere_descripcion: boolean; destinatario: string; destinatario_ruc: boolean; proveedor: string; comprador: string; establecimientos: boolean; llegada: boolean; nota_salida: string | null }
export interface LugarInei { ubigeo: string; departamento: string; provincia: string; distrito: string; observacion: string | null }
export interface ContextoGreSimulada {
  empresas: { id: number; nombre: string; razon_social: string | null; ruc: string }[];
  almacen: { codigo: string; nombre: string; partida: { ubigeo: string; direccion: string; lugar: LugarInei | null } | null } | null;
  catalogo: { version: string; norma: string; motivos: MotivoCatalogo[] };
  modalidades: { codigo: string; nombre: string }[]; unidades_peso: { codigo: string; nombre: string }[]; numeracion: string;
}
export interface PuntoSimulado { ubigeo: string; direccion: string; establecimiento: string | null; lugar?: LugarInei | null }
export interface RespuestaSimulada { id: number; escenario: string; escenario_texto: string; estado_resultante: string; codigo: string; mensaje: string; origen: string; creado_en: string }
export interface GreSimulada {
  id: number; numero: string; simulada: true; origen: 'SIMULADOR_LOCAL'; validez_tributaria: false; emitida_por_sunat: false;
  estado: 'SIMULADA_PREPARADA' | 'SIMULADA_ACEPTADA' | 'SIMULADA_RECHAZADA' | 'SIMULADA_ERROR_TECNICO'; estado_texto: string;
  proyecto_id: number; proyecto_nombre: string | null; almacen_codigo: string | null; remitente: { ruc: string; razon_social: string | null; nombre: string };
  fecha_emision: string; fecha_traslado: string; observacion: string | null;
  traslado: { motivo: string; motivo_nombre: string | null; motivo_descripcion: string | null; modalidad: string; modalidad_nombre: string | null; destinatario: { tipo_documento: string; documento: string; nombre: string };
    partida: PuntoSimulado; llegada: PuntoSimulado | null; peso_bruto: string; unidad_peso: string; transportista: { ruc: string; razon_social: string } | null; vehiculo_placa: string | null;
    conductor: { nombre: string; licencia: string } | null; vehiculo_m1_l: boolean };
  materiales: [number, string][]; materiales_detalle: { producto_id: number; cantidad: string; codigo: string | null; descripcion: string | null; unidad: string | null }[];
  emitida_por_id: number; emitida_por_nombre: string | null; aprobada_por_id: number | null; aprobada_por_nombre: string | null; aprobada_en: string | null;
  movimiento_id: number | null; salida: 'SALIDA_CONFIRMADA' | 'SALIDA_REVERTIDA' | null; respuestas: RespuestaSimulada[];
  reintentable: boolean; aprobable: boolean; salida_disponible: boolean; leyendas: string[]; creado_en: string;
}
export type EscenarioSimulado = 'ACEPTACION' | 'RECHAZO' | 'ERROR_TECNICO';

export const capacidadGreSimulada = async () => (await api.get<CapacidadGreSimulada>('/api/gre-simulada/capacidad')).data;
export const contextoGreSimulada = async () => (await api.get<ContextoGreSimulada>('/api/gre-simulada/contexto')).data;
export const listarGreSimuladas = async () => (await api.get<GreSimulada[]>('/api/gre-simulada')).data;
export const obtenerGreSimulada = async (id: number) => (await api.get<GreSimulada>(`/api/gre-simulada/${id}`)).data;
export const emitirGreSimulada = async (datos: Record<string, unknown>) => (await api.post<GreSimulada>('/api/gre-simulada', datos)).data;
export const responderGreSimulada = async (id: number, escenario: EscenarioSimulado, clave_idempotencia: string) =>
  (await api.post<GreSimulada>(`/api/gre-simulada/${id}/respuestas`, { escenario, clave_idempotencia })).data;
export const aprobarGreSimulada = async (id: number) => (await api.post<GreSimulada>(`/api/gre-simulada/${id}/aprobar`)).data;
/** Mismo endpoint para ver y descargar: el visor de UAT-002 descarga exactamente los bytes que mostró. */
export const pdfGreSimulada = (id: number) => obtenerArchivoApi(`/api/gre-simulada/${id}/pdf`);
export const ubigeoInei = async (codigo: string) => (await api.get<LugarInei>(`/api/gre-externas/catalogo/ubigeo/${codigo}`)).data;
