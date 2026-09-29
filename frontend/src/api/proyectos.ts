import { api } from "./client";


export async function listarProyectos(
  params?: {
    buscar?: string;
    soloActivos?: boolean;
  }
): Promise<any[]> {

  const respuesta =
    await api.get(
      "/api/proyectos",
      {
        params
      }
    );

  return respuesta.data;

}


export async function obtenerProyectos(){

  return listarProyectos();

}


export async function crearProyecto(
  datos:any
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
  nombre:string
){

  const respuesta =
    await api.patch(
      `/api/proyectos/${id}/nombre`,
      {
        nombre,
      }
    );

  return respuesta.data;

}



export async function cambiarEstadoProyecto(
  id:number,
  estado:string | boolean
){

  const respuesta =
    await api.patch(
      `/api/proyectos/${id}/estado`,
      {
        estado,
      }
    );

  return respuesta.data;

}



