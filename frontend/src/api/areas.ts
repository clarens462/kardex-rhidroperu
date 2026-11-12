import { api } from './client';

// UAT-010: Áreas de la empresa (maestro areas_organizacionales). El servidor decide permisos y organización.
export interface CapacidadesAreas { ver: boolean; gestionar: boolean; configurar_requerimientos: boolean }
export type SistemaArea = 'INICIAL' | 'TECNICA' | null;
export interface AlmacenConfig { almacen_id: number; codigo: string; nombre: string; activo: boolean; almacen_activo: boolean; catalogo_abierto: boolean; productos: number }
// UAT-010B: «Solo usuarios de esta área» y sus excepciones explícitas. El servidor las aplica al crear el requerimiento.
export interface ExcepcionArea { usuario_id: number; username: string; nombre: string; activo: boolean; alcance: 'AREA' | 'EMPRESA' }
export interface CandidatoExcepcion { id: number; username: string; nombre: string; rol: string; area: string | null; excepcion: 'AREA' | 'EMPRESA' | null }
export interface ConfiguracionArea {
  id: number; codigo: string; nombre: string; habilitada: boolean; area_organizacional_id: number | null; almacenes: number; total: number; pendientes: number;
  solo_usuarios_area: boolean; detalle_almacenes?: AlmacenConfig[]; quien_puede_pedir?: 'TODOS_CON_PERMISO' | 'SOLO_USUARIOS_AREA'; excepciones?: ExcepcionArea[];
}
export interface Referencia { id: number; nombre: string | null }
export interface AreaFila {
  id: number; codigo: string; nombre: string; descripcion: string | null; activo: boolean; sistema: SistemaArea; nivel: number;
  area_superior: Referencia | null; responsable: Referencia | null; trabajadores: number; usuarios: number; subareas_activas: number; configuracion: ConfiguracionArea | null;
}
export interface Comprobacion { clave: string; estado: 'BLOQUEA' | 'OK'; cantidad: number; texto: string }
export interface ResultadoComprobacion { puede: boolean; comprobaciones: Comprobacion[] }
export interface TrabajadorArea { id: number; nombre: string; documento: string | null; cargo: string | null; activo: boolean; responsable: boolean }
export interface UsuarioArea { id: number; username: string; nombre: string; rol: string; activo: boolean; propio: boolean; proyectos: number }
export interface AreaDetalle extends AreaFila { personas_trabajadores: TrabajadorArea[]; personas_usuarios: UsuarioArea[]; comprobacion: ResultadoComprobacion | null; capacidades: CapacidadesAreas }
export interface Indicadores { areas_activas: number; areas_total: number; trabajadores_sin_area: number; areas_con_requerimientos: number; almacenes_asociados: number; requerimientos_pendientes: number; configuraciones_sin_area: number; codigos_sin_area: string[] }
export interface ListadoAreas { areas: AreaFila[]; indicadores: Indicadores; capacidades: CapacidadesAreas }
export interface Candidato { id: number; nombre: string; documento: string | null; cargo: string | null; area: Referencia | null; texto_anterior: string | null }
export interface Candidatos { items: Candidato[]; sin_area: number; todos: number }
export interface ConfigSinArea extends ConfiguracionArea { almacenes_codigos: string[] }
export interface PermisoEfectivo { codigo: string; descripcion: string; fuentes: ('ROL' | 'PERSONAL')[]; alcances: string[]; otorgado_por: string | null; toda_la_empresa: boolean; efectivo: boolean }
export interface PermisosEfectivos {
  usuario: { id: number; username: string; nombre: string; rol: string; activo: boolean; area: { id: number; codigo: string; nombre: string; activo: boolean } | null };
  bloqueo: string | null; permisos: PermisoEfectivo[]; por_rol: number; personales: number; permisos_por_area: number; proyectos: string[]; aprobaciones: string[];
}
export interface DatosArea { nombre: string; descripcion: string | null; area_superior_id: number | null; responsable_trabajador_id: number | null }

const base = '/api/areas';
export const capacidadesAreas = async () => (await api.get<CapacidadesAreas>(`${base}/capacidades`)).data;
export const listarAreasEmpresa = async () => (await api.get<ListadoAreas>(base)).data;
export const detalleArea = async (id: number) => (await api.get<AreaDetalle>(`${base}/${id}`)).data;
export const comprobarDesactivacion = async (id: number) => (await api.get<ResultadoComprobacion>(`${base}/${id}/comprobacion-desactivar`)).data;
export const crearAreaEmpresa = async (datos: DatosArea & { codigo: string }) => (await api.post<{ id: number }>(base, datos)).data;
export const editarAreaEmpresa = async (id: number, datos: DatosArea) => (await api.patch(`${base}/${id}`, datos)).data;
export const cambiarEstadoArea = async (id: number, activo: boolean, motivo: string | null) => (await api.post(`${base}/${id}/estado`, { activo, motivo })).data;
export const candidatosTrabajadores = async (buscar: string, alcance: 'sin_area' | 'todos') => (await api.get<Candidatos>(`${base}/trabajadores`, { params: { buscar: buscar || undefined, alcance } })).data;
export const asignarTrabajadores = async (id: number, trabajador_ids: number[]) => (await api.post<{ asignados: number; movidos: number; sin_cambio: number }>(`${base}/${id}/trabajadores`, { trabajador_ids })).data;
export const quitarTrabajador = async (id: number, trabajadorId: number) => (await api.delete(`${base}/${id}/trabajadores/${trabajadorId}`)).data;
export const cambiarAreaUsuario = async (usuarioId: number, area_id: number) => (await api.put(`${base}/usuarios/${usuarioId}/area`, { area_id })).data;
export const permisosEfectivos = async (usuarioId: number) => (await api.get<PermisosEfectivos>(`${base}/usuarios/${usuarioId}/permisos-efectivos`)).data;
export const configuracionesSinArea = async () => (await api.get<ConfigSinArea[]>(`${base}/configuraciones-sin-area`)).data;
export const crearConfiguracion = async (id: number, codigo: string) => (await api.post(`${base}/${id}/configuracion`, { codigo })).data;
export const vincularConfiguracion = async (id: number, configuracion_id: number) => (await api.post(`${base}/${id}/configuracion/vincular`, { configuracion_id })).data;
export const fijarAlcanceRequerimientos = async (id: number, solo_usuarios_area: boolean, motivo: string) => (await api.put(`${base}/${id}/configuracion/alcance`, { solo_usuarios_area, motivo })).data;
export const candidatosExcepcion = async (id: number) => (await api.get<CandidatoExcepcion[]>(`${base}/${id}/excepciones/candidatos`)).data;
export const otorgarExcepcion = async (id: number, usuario_id: number, toda_la_empresa: boolean, motivo: string) => (await api.post(`${base}/${id}/excepciones`, { usuario_id, toda_la_empresa, motivo })).data;
export const revocarExcepcion = async (id: number, usuario_id: number, toda_la_empresa: boolean, motivo: string) => (await api.post(`${base}/${id}/excepciones/revocar`, { usuario_id, toda_la_empresa, motivo })).data;
