import { api } from "./client";
import { compartirLectura } from "./lecturasSesion";

import type {
  InventarioCerrarCrear,
  InventarioConteosGuardar,
  InventarioCrear,
  InventarioFisico,
  InventarioListado,
} from "../types/inventarioFisico";


export async function listarInventariosFisicos(
  params?: {
    almacen_codigo?: string;
    estado?: string;
  },
): Promise<InventarioListado> {
  const response = await api.get<InventarioListado>(
    "/api/inventarios-fisicos",
    {
      params,
    },
  );

  return response.data;
}


export async function obtenerInventarioFisico(
  inventarioId: number,
): Promise<InventarioFisico> {
  const response = await api.get<InventarioFisico>(
    `/api/inventarios-fisicos/${inventarioId}`,
  );

  return response.data;
}


export async function crearInventarioFisico(
  datos: InventarioCrear,
): Promise<InventarioFisico> {
  const response = await api.post<InventarioFisico>(
    "/api/inventarios-fisicos",
    datos,
  );

  return response.data;
}


export async function iniciarInventarioFisico(
  inventarioId: number,
): Promise<InventarioFisico> {
  const response = await api.post<InventarioFisico>(
    `/api/inventarios-fisicos/${inventarioId}/iniciar`,
  );

  return response.data;
}


export async function guardarConteosInventario(
  inventarioId: number,
  datos: InventarioConteosGuardar,
): Promise<InventarioFisico> {
  const response = await api.put<InventarioFisico>(
    `/api/inventarios-fisicos/${inventarioId}/conteos`,
    datos,
  );

  return response.data;
}


export async function analizarInventarioFisico(
  inventarioId: number,
): Promise<InventarioFisico> {
  const response = await api.post<InventarioFisico>(
    `/api/inventarios-fisicos/${inventarioId}/analizar`,
  );

  return response.data;
}


export async function volverConteoInventario(
  inventarioId: number,
): Promise<InventarioFisico> {
  const response = await api.post<InventarioFisico>(
    `/api/inventarios-fisicos/${inventarioId}/volver-conteo`,
  );

  return response.data;
}


export async function cancelarInventarioFisico(
  inventarioId: number,
): Promise<InventarioFisico> {
  const response = await api.post<InventarioFisico>(
    `/api/inventarios-fisicos/${inventarioId}/cancelar`,
  );

  return response.data;
}


export async function simularCierreInventario(
  inventarioId: number,
  datos: InventarioCerrarCrear,
): Promise<InventarioFisico> {
  const response = await api.post<InventarioFisico>(
    `/api/inventarios-fisicos/${inventarioId}/cerrar/simular`,
    datos,
  );

  return response.data;
}


export async function cerrarInventarioFisico(
  inventarioId: number,
  datos: InventarioCerrarCrear,
): Promise<InventarioFisico> {
  const response = await api.post<InventarioFisico>(
    `/api/inventarios-fisicos/${inventarioId}/cerrar`,
    datos,
  );

  return response.data;
}

export type CapacidadesInventario = Record<string, boolean>;
export const capacidadesInventario = (): Promise<CapacidadesInventario> => compartirLectura("/api/inventarios-fisicos/capacidades", async () => (await api.get<CapacidadesInventario>("/api/inventarios-fisicos/capacidades")).data);
