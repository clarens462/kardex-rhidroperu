import { api } from './client';
import type { RolUsuario, Usuario } from '../types/auth';

export interface UsuarioCrear {username:string;nombre:string;email:string|null;password:string;rol:RolUsuario;area_organizacional_id:number;proveedor_id:number|null}
export async function listarUsuarios(){return (await api.get<Usuario[]>('/api/usuarios')).data;}
export async function crearUsuario(datos:UsuarioCrear){return (await api.post<Usuario>('/api/usuarios',datos)).data;}
export async function cambiarEstadoUsuario(id:number,activo:boolean){return (await api.patch<Usuario>(`/api/usuarios/${id}/estado`,{activo})).data;}

export interface AreaUsuario { id: number; codigo: string; nombre: string }
export async function listarAreasUsuario() { return (await api.get<AreaUsuario[]>('/api/usuarios/areas-organizacionales')).data; }
