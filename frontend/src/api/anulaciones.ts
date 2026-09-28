import { api } from "./client";

export async function anularMovimiento(
  movimientoId: number,
  motivo: string
) {
  const response = await api.post(
    `/api/anulaciones/movimiento/${movimientoId}`,
    null,
    {
      params: {
        motivo,
      },
    }
  );

  return response.data;
}
