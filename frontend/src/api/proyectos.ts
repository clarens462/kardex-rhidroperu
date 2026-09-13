import { api } from "./client";

import type {
  Proyecto,
  ProyectoCrear,
} from "../types/proyecto";


interface ListarProyectosParams {
  buscar?: string;
  soloActivos?: boolean;
}


export async function listarProyectos(
  parametros: ListarProyectosParams = {},
): Promise<Proyecto[]> {
  const response = await api.get<Proyecto[]>(
    "/api/proyectos",
    {
      params: {
        buscar:
          parametros.buscar ||
          undefined,
        solo_activos:
          parametros.soloActivos ??
          false,
      },
    },
  );

  return response.data;
}


export async function crearProyecto(
  datos: ProyectoCrear,
): Promise<Proyecto> {
  const response = await api.post<Proyecto>(
    "/api/proyectos",
    datos,
  );

  return response.data;
}


export async function cambiarEstadoProyecto(
  proyectoId: number,
  activo: boolean,
): Promise<Proyecto> {
  const response = await api.patch<Proyecto>(
    `/api/proyectos/${proyectoId}/estado`,
    {
      activo,
    },
  );

  return response.data;
}



export async function editarNombreProyecto(
  proyectoId: number,
  nombre: string,
): Promise<Proyecto> {
  const response = await api.patch<Proyecto>(
    `/api/proyectos/${proyectoId}`,
    {
      nombre,
    },
  );

  return response.data;
}
