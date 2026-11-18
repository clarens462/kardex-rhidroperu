import { api } from './client';
import type { RolUsuario, Usuario } from '../types/auth';

export interface UsuarioCrear {username:string;nombre:string;email:string|null;password:string;rol:RolUsuario;area_organizacional_id:number;proveedor_id:number|null;exigir_cambio_clave:boolean}
export async function listarUsuarios(){return (await api.get<Usuario[]>('/api/usuarios')).data;}
export async function crearUsuario(datos:UsuarioCrear){return (await api.post<Usuario>('/api/usuarios',datos)).data;}
export async function cambiarEstadoUsuario(id:number,activo:boolean){return (await api.patch<Usuario>(`/api/usuarios/${id}/estado`,{activo})).data;}

export interface AreaUsuario { id: number; codigo: string; nombre: string }
export async function listarAreasUsuario() { return (await api.get<AreaUsuario[]>('/api/usuarios/areas-organizacionales')).data; }

export interface CapacidadUsuario { codigo: string; descripcion: string; asignada: boolean; puedes_delegar: boolean }
export interface CapacidadesUsuario { usuario_id: number; rol: RolUsuario; editable: boolean; capacidades: CapacidadUsuario[] }
export interface ClaveTemporal { usuario_id: number; username: string; clave_temporal: string; aviso: string }
export async function cambiarRolUsuario(id:number,rol:RolUsuario,proveedor_id:number|null){return (await api.patch<Usuario>(`/api/usuarios/${id}/rol`,{rol,proveedor_id})).data;}
export async function restablecerClaveUsuario(id:number){return (await api.post<ClaveTemporal>(`/api/usuarios/${id}/restablecer-clave`)).data;}
export async function obtenerCapacidadesUsuario(id:number){return (await api.get<CapacidadesUsuario>(`/api/usuarios/${id}/capacidades`)).data;}
export async function configurarCapacidadesUsuario(id:number,codigos:string[]){return (await api.put<CapacidadesUsuario>(`/api/usuarios/${id}/capacidades`,{codigos})).data;}
