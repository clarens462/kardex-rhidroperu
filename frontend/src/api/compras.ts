import { api } from "./client";

import type {
  CompraAlmacen,
  CompraCrear,
  CompraProducto,
  CompraProductoCrear,
  CompraProveedor,
  CompraProveedorCrear,
  CompraRespuesta,
  CompraRegistroRespuesta,
  CompraHistorialListado,
} from "../types/compra";


export async function obtenerAlmacenesCompra(): Promise<
  CompraAlmacen[]
> {
  const response = await api.get<CompraAlmacen[]>(
    "/api/compras/catalogos/almacenes",
  );

  return response.data;
}


export async function obtenerUnidadesCompra(): Promise<
  string[]
> {
  const response = await api.get<string[]>(
    "/api/compras/catalogos/unidades",
  );

  return response.data;
}


export async function obtenerProveedoresCompra(): Promise<
  CompraProveedor[]
> {
  const response = await api.get<CompraProveedor[]>(
    "/api/compras/catalogos/proveedores",
  );

  return response.data;
}


export async function buscarProductosCompra(
  buscar = "",
): Promise<CompraProducto[]> {
  const response = await api.get<CompraProducto[]>(
    "/api/compras/catalogos/productos",
    {
      params: {
        buscar: buscar || undefined,
        limite: 50,
      },
    },
  );

  return response.data;
}


export async function simularCompra(
  datos: CompraCrear,
): Promise<CompraRespuesta> {
  const response = await api.post<CompraRespuesta>(
    "/api/compras/simular",
    datos,
  );

  return response.data;
}


export async function registrarCompra(
  datos: CompraCrear,
): Promise<CompraRegistroRespuesta> {
  const response = await api.post<CompraRegistroRespuesta>(
    "/api/compras",
    datos,
  );

  return response.data;
}


export async function crearProveedorCompra(
  datos: CompraProveedorCrear,
): Promise<CompraProveedor> {
  const response =
    await api.post<CompraProveedor>(
      "/api/compras/catalogos/proveedores",
      datos,
    );

  return response.data;
}


export async function crearProductoCompra(
  datos: CompraProductoCrear,
): Promise<CompraProducto> {
  const response =
    await api.post<CompraProducto>(
      "/api/compras/catalogos/productos",
      datos,
    );

  return response.data;
}




export async function obtenerHistorialCompras(
  pagina = 1,
  limite = 25,
): Promise<CompraHistorialListado> {
  const response =
    await api.get<CompraHistorialListado>(
      "/api/compras/historial",
      {
        params: {
          pagina,
          limite,
        },
      },
    );

  return response.data;
}
