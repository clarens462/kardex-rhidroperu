import { almacenesOperativos } from './almacenes';
import { api } from "./client";

export interface GreExternaParaSalida {
  id: number; numero: string; ruc_emisor: string; proyecto_id: number; fecha_traslado: string; estado: string;
  verificado_por_nombre: string | null; verificado_en: string | null;
  materiales_detalle: { producto_id: number; cantidad: string; codigo: string | null; descripcion: string | null; unidad: string | null }[];
  salida_registrada: boolean; salida_ensayo_disponible: boolean;
  situacion_fiscal: string; salida_aprobada_por_id: number | null;
}

// Solo GRE vigentes cuya salida ya aprobó un responsable habilitado; el servidor vuelve a comprobarlo todo al confirmar.
export const listarGreExternasParaSalida = async () => (await api.get<GreExternaParaSalida[]>('/api/gre-externas')).data.filter(g => g.estado === 'VERIFICADA_MANUAL' && !g.salida_registrada && g.situacion_fiscal === 'VIGENTE' && g.salida_aprobada_por_id != null);

import type {
  EntregaAnular,
  EntregaAnulacionRespuesta,
  EntregaCrear,
  EntregaRespuesta,
  EntregaStockListado,
  EntregaRegistroRespuesta,
} from "../types/entrega";


export async function buscarStockEntrega(
  buscar = "",
): Promise<EntregaStockListado> {
  const response =
    await api.get<EntregaStockListado>(
      "/api/stock",
      {
        params: {
          buscar:
            buscar.trim() ||
            undefined,
          almacen: (await almacenesOperativos()).PRINCIPAL?.codigo,
          solo_disponibles: true,
          solo_activos: true,
          pagina: 1,
          limite: 30,
        },
      },
    );

  return response.data;
}


export async function simularEntrega(
  datos: EntregaCrear,
): Promise<EntregaRespuesta> {
  const response =
    await api.post<EntregaRespuesta>(
      "/api/entregas/simular",
      datos,
    );

  return response.data;
}


export async function registrarEntrega(
  datos: EntregaCrear,
): Promise<EntregaRegistroRespuesta> {
  const response =
    await api.post<EntregaRegistroRespuesta>(
      "/api/entregas",
      datos,
    );

  return response.data;
}



export async function anularEntrega(
  movimientoId: number,
  datos: EntregaAnular,
): Promise<EntregaAnulacionRespuesta> {
  const response =
    await api.post<EntregaAnulacionRespuesta>(
      `/api/entregas/${movimientoId}/anular`,
      datos,
    );

  return response.data;
}
