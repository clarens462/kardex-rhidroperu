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
  CompraHistorialFiltros,
  CompraHistorialDetalle,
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
  return (await obtenerCatalogoProveedoresCompra()).proveedores;
}

export async function obtenerCatalogoProveedoresCompra() {
  const response = await api.get<CompraProveedor[]>(
    "/api/compras/catalogos/proveedores",
  );

  return { proveedores: response.data, ofertaDisponible: response.headers['x-proveedores-oferta'] === '1' };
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

export interface CatalogoProductosPagina { items: CompraProducto[]; total: number; pagina: number; limite: number }
export async function consultarProductosCompra(buscar = '', pagina = 1, unidad = ''): Promise<CatalogoProductosPagina> {
  return (await api.get<CatalogoProductosPagina>('/api/compras/catalogos/productos', { params: { buscar: buscar || undefined, pagina, limite: 50, paginado: true, unidad: unidad || undefined } })).data;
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
  filtros: CompraHistorialFiltros = {},
): Promise<CompraHistorialListado> {
  const response =
    await api.get<CompraHistorialListado>(
      "/api/compras/historial",
      {
        params: {
          pagina,
          limite,
          ...filtros,
        },
      },
    );

  return response.data;
}

export async function obtenerDetalleHistorialCompra(id: number, signal?: AbortSignal): Promise<CompraHistorialDetalle> {
  return (await api.get<CompraHistorialDetalle>(`/api/compras/historial/${id}`, { signal })).data;
}

export async function recibirCompraDesdePago(id: number, datos: { fecha: string; documento_pendiente: boolean; tipo_documento: string | null; numero_documento: string | null; motivo_factura_pendiente: string | null; observacion: string | null; clave_idempotencia: string; detalles: { pago_detalle_id: number; cantidad: string }[] }) {
  return (await api.post<import('../types/compra').CompraRegistroRespuesta>(`/api/compras/desde-pago/${id}`, datos)).data;
}
