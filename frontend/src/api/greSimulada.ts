import { api, obtenerArchivoApi } from './client';

/** UAT-004: GRE simulada de ensayo. El servidor decide si la instancia está autorizada; la pantalla solo refleja esa respuesta. */
export const AVISO_ENSAYO = 'Instancia de ensayo con datos sintéticos. La GRE simulada no se envía a SUNAT, no tiene validez tributaria y no autoriza un traslado real.';
export interface CapacidadGreSimulada { habilitado: boolean; puede_emitir: boolean; puede_aprobar: boolean; politica_aprobacion?: PoliticaAprobacion | null }
/** UAT-007: aprobación interna de la organización. No es la aceptación de SUNAT. */
export type PoliticaAprobacion = 'APROBACION_OBLIGATORIA' | 'SIN_APROBACION_ADICIONAL';
/** UAT-006/007: etapa única derivada por el servidor del estado persistido. */
export interface FlujoGreSimulada {
  etapa: 'PENDIENTE_RESPUESTA' | 'RECHAZADA' | 'PENDIENTE_APROBACION' | 'LISTA_PARA_SALIDA' | 'SALIDA_EN_COLA' | 'SALIDA_REGISTRADA';
  texto: string; documento: 'PENDIENTE' | 'ACEPTACION_SIMULADA' | 'RECHAZO_SIMULADO'; aprobacion: 'EN_ESPERA' | 'PENDIENTE' | 'APROBADA' | 'NO_REQUERIDA';
}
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
    conductor: { nombre: string; licencia: string; tipo_documento?: string; documento?: string } | null; vehiculo_m1_l: boolean; comprador?: { tipo_documento: string; documento: string; nombre: string } | null;
    proveedor?: { tipo_documento: string; documento: string; nombre: string } | null;
    origen_datos?: { version: string; campos: Record<string, { fuente: FuenteDato; ref?: Record<string, unknown>; valor_maestro?: unknown; confirmado_por_id?: number }>; almacen_stock?: string | null } | null };
  materiales: [number, string][]; materiales_detalle: { producto_id: number; cantidad: string; codigo: string | null; descripcion: string | null; unidad: string | null }[];
  emitida_por_id: number; emitida_por_nombre: string | null; aprobada_por_id: number | null; aprobada_por_nombre: string | null; aprobada_en: string | null;
  movimiento_id: number | null; salida: 'SALIDA_CONFIRMADA' | 'SALIDA_REVERTIDA' | null; respuestas: RespuestaSimulada[];
  reintentable: boolean; aprobable: boolean; salida_disponible: boolean; leyendas: string[]; creado_en: string;
  politica_aprobacion: PoliticaAprobacion; politica_aprobacion_texto: string; politica_version: number | null; politica_anterior_a_uat007: boolean;
  politica_vigente: PoliticaAprobacion; requiere_aprobacion: boolean; flujo: FlujoGreSimulada;
}
export type EscenarioSimulado = 'ACEPTACION' | 'RECHAZO' | 'ERROR_TECNICO';
/** UAT-008: la guía tal como se emitiría (dry-run del servidor, nada se guarda) o una ya emitida. */
export type VistaGreSimulada = Omit<GreSimulada, 'id' | 'numero'> & { id: number | null; numero: string | null; numero_previsto?: string; vista_previa?: boolean };

export const capacidadGreSimulada = async () => (await api.get<CapacidadGreSimulada>('/api/gre-simulada/capacidad')).data;
export const contextoGreSimulada = async () => (await api.get<ContextoGreSimulada>('/api/gre-simulada/contexto')).data;
export const listarGreSimuladas = async () => (await api.get<GreSimulada[]>('/api/gre-simulada')).data;
export const obtenerGreSimulada = async (id: number) => (await api.get<GreSimulada>(`/api/gre-simulada/${id}`)).data;
export const emitirGreSimulada = async (datos: Record<string, unknown>) => (await api.post<GreSimulada>('/api/gre-simulada', datos)).data;
export const vistaPreviaGreSimulada = async (datos: Record<string, unknown>) => (await api.post<VistaGreSimulada>('/api/gre-simulada/vista-previa', datos)).data;
export const responderGreSimulada = async (id: number, escenario: EscenarioSimulado, clave_idempotencia: string) =>
  (await api.post<GreSimulada>(`/api/gre-simulada/${id}/respuestas`, { escenario, clave_idempotencia })).data;
export const aprobarGreSimulada = async (id: number) => (await api.post<GreSimulada>(`/api/gre-simulada/${id}/aprobar`)).data;
/** Mismo endpoint para ver y descargar: el visor de UAT-002 descarga exactamente los bytes que mostró. */
export const pdfGreSimulada = (id: number) => obtenerArchivoApi(`/api/gre-simulada/${id}/pdf`);
export const ubigeoInei = async (codigo: string) => (await api.get<LugarInei>(`/api/gre-externas/catalogo/ubigeo/${codigo}`)).data;

/** UAT-005: lo que Kardex ya sabe para la entrega. La pantalla lo precarga; al emitir, el servidor relee cada maestro y decide el origen. */
export type FuenteDato = 'ALMACEN' | 'PROYECTO' | 'EMPRESA' | 'MAESTRO_TRANSPORTE' | 'PROVEEDOR' | 'PRODUCTOS' | 'ENTREGA' | 'MANUAL';
export type ClaseCampo = 'OBLIGATORIO' | 'OPCIONAL' | 'NO_APLICA';
export type CampoMatriz = 'motivo_descripcion' | 'destinatario' | 'comprador' | 'proveedor' | 'partida' | 'partida_establecimiento' | 'llegada' | 'llegada_establecimiento'
  | 'peso_bruto' | 'transportista' | 'vehiculo' | 'conductor';
export interface PuntoOrigen { almacen_id: number; codigo: string; nombre: string; principal: boolean; direccion: string | null; ubigeo: string | null; lugar: LugarInei | null; establecimiento: string | null; faltantes: string[] }
/** UAT-008: condición fiscal del lugar de recepción (null = sin clasificar). */
export type ClasificacionUbicacion = 'ESTABLECIMIENTO_PROPIO' | 'OBRA_CLIENTE' | 'PUNTO_OPERATIVO' | 'OTRO';
export const CLASIFICACION_TEXTO: Record<ClasificacionUbicacion, string> = { ESTABLECIMIENTO_PROPIO: 'Establecimiento fiscal propio', OBRA_CLIENTE: 'Obra o ubicación de cliente',
  PUNTO_OPERATIVO: 'Punto operativo / recepción', OTRO: 'Otro punto físico' };
export interface PuntoDestino { proyecto_id: number; nombre: string; tipo: string; direccion: string | null; ubigeo: string | null; lugar: LugarInei | null; heredada_de: string | null; establecimiento: string | null;
  clasificacion: ClasificacionUbicacion | null; punto_recepcion: string | null; faltantes: string[] }
export interface ConductorMaestro { id: number; tipo_documento: string; documento: string; nombre: string; nombres: string; apellidos: string; licencia: string; faltantes: string[] }
export interface VehiculoMaestro { id: number; placa: string; descripcion: string | null; conductor_habitual_id: number | null; faltantes: string[] }
export interface TransportistaMaestro { id: number; ruc: string | null; razon_social: string; faltantes: string[] }
export interface PesoCalculado { calculable: boolean; totales: Partial<Record<'KGM' | 'TNE', string>>; lineas: { producto_id: number; codigo: string; unidad: string; cantidad: string; peso_unitario: string; unidad_peso: string; subtotal_kgm: string }[];
  faltantes: { producto_id: number; codigo: string | null; descripcion: string | null; unidad: string | null }[] }
export interface Autocompletado {
  version: string; fuentes: Record<FuenteDato, string>;
  empresa: { id: number; ruc: string; razon_social: string; fuente: 'PROYECTO' | 'UNICA' } | null;
  almacen_stock: { codigo: string; nombre: string } | null; origenes: PuntoOrigen[]; destinos: PuntoDestino[];
  transporte: { acceso: boolean; conductores: ConductorMaestro[]; vehiculos: VehiculoMaestro[]; transportistas: TransportistaMaestro[] };
  peso: PesoCalculado; configurar: { almacenes: boolean; proyectos: boolean; productos: boolean; transporte: boolean };
  matrices: Record<string, Record<CampoMatriz, ClaseCampo>>; matriz_general: { campo: string; clase: string; condicion: string }[];
}
export const autocompletarGreSimulada = async (proyecto_id: number, detalles: { producto_id: number; cantidad: number }[]) =>
  (await api.post<Autocompletado>('/api/gre-simulada/autocompletar', { proyecto_id, detalles })).data;
export const registrarConductorMaestro = async (datos: { tipo_documento: string; numero_documento: string; nombres: string; apellidos: string; licencia: string }) =>
  (await api.post<ConductorMaestro>('/api/gre-simulada/maestro/conductores', datos)).data;
export const registrarVehiculoMaestro = async (datos: { placa: string; descripcion: string | null; conductor_habitual_id: number | null }) =>
  (await api.post<VehiculoMaestro>('/api/gre-simulada/maestro/vehiculos', datos)).data;
