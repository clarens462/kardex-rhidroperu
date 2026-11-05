import { api } from "./client";
import { compartirLectura } from './lecturasSesion';
import type { Proyecto, ProyectoCrear, TipoProyecto } from "../types/proyecto";


export async function listarProyectos(
  params?: {
    buscar?: string;
    soloActivos?: boolean;
    empresaId?: number;
  }
): Promise<Proyecto[]> {

  const respuesta =
    await api.get(
      "/api/proyectos",
      {
        params: { buscar: params?.buscar, solo_activos: params?.soloActivos, empresa_id: params?.empresaId }
      }
    );

  return respuesta.data;

}


export async function obtenerProyectos(){

  return listarProyectos();

}

export interface CapacidadesProyectos {
  ver: boolean;
  crear: boolean;
  editar: boolean;
  cambiar_estado: boolean;
}

export async function obtenerCapacidadesProyectos(): Promise<CapacidadesProyectos> {
  return compartirLectura('/api/proyectos/capacidades', async () => (await api.get<CapacidadesProyectos>('/api/proyectos/capacidades')).data);
}


export async function crearProyecto(
  datos:ProyectoCrear
){

  const respuesta =
    await api.post(
      "/api/proyectos",
      datos
    );

  return respuesta.data;

}


export async function editarNombreProyecto(
  id:number,
  nombre:string,
  empresa_id?:number,
  jerarquia?: { tipo: TipoProyecto; padre_id: number | null },
  ubicacion?: { direccion: string | null; ubigeo: string | null }
){

  const respuesta =
    await api.patch(
      `/api/proyectos/${id}`,
      {
        nombre,
        empresa_id,
        ...jerarquia,
        ...ubicacion,
      }
    );

  return respuesta.data;

}



export async function cambiarEstadoProyecto(
  id:number,
  activo:boolean
){

  const respuesta =
    await api.patch(
      `/api/proyectos/${id}/estado`,
      {
        activo,
      }
    );

  return respuesta.data;

}

export interface ProyectoAsignacion { usuario_id: number; proyecto_id: number; activo: boolean }
export interface InventarioAsignaciones {
  usuarios: Array<{ id: number; nombre: string; username: string; rol: string; activo: boolean; sin_asignaciones: boolean }>;
  proyectos: Array<{ id: number; nombre: string; estado: string; sin_asignaciones: boolean }>;
  asignaciones: ProyectoAsignacion[];
}

export async function obtenerAsignacionesProyectos(): Promise<InventarioAsignaciones> {
  return (await api.get<InventarioAsignaciones>('/api/proyectos/asignaciones')).data;
}

export async function establecerAsignacionProyecto(proyectoId: number, usuarioId: number, activo: boolean): Promise<ProyectoAsignacion> {
  return (await api.put<ProyectoAsignacion>(`/api/proyectos/${proyectoId}/usuarios/${usuarioId}`, { activo })).data;
}



