import { api } from "./client";
import type { Requerimiento } from "../types/requerimiento";


export async function obtenerRequerimientos(params?: { estado?: string; buscar?: string; limite?: number; offset?: number }): Promise<{ total: number; items: Requerimiento[] }> {

  const respuesta =
    await api.get(
      "/api/requerimientos", { params }
    );

  return respuesta.data;

}


export async function obtenerRequerimiento(
  id:number
){

  const respuesta =
    await api.get(
      `/api/requerimientos/${id}`
    );

  return respuesta.data;

}


export async function obtenerCatalogosRequerimiento(){

  const respuesta =
    await api.get(
      "/api/requerimientos/catalogos"
    );

  return respuesta.data;

}


export async function buscarProductosRequerimiento(
  area_codigo:string,
  almacen_codigo:string,
  buscar:string
){

  const respuesta =
    await api.get(
      "/api/requerimientos/catalogos/productos",
      {
        params:{
          area_codigo,
          almacen_codigo,
          buscar,
          limite:50,
        }
      }
    );

  return respuesta.data;

}


export async function crearRequerimiento(
  datos:any
){

  const respuesta =
    await api.post(
      "/api/requerimientos",
      datos
    );

  return respuesta.data;

}


export async function enviarRequerimiento(
  id:number,
  comentario:string=""
){

  const respuesta =
    await api.post(
      `/api/requerimientos/${id}/enviar`,
      {
        comentario,
      }
    );

  return respuesta.data;

}



