import { api } from './client';

export interface EmpresaGestionada {
  razon_social?: string | null; domicilio_fiscal?: string | null; direccion_documentos?: string | null;
  id: number; nombre: string; codigo: string | null; ruc: string | null; actualizado_en: string;
  tipo: 'PRINCIPAL' | 'VINCULADA'; activo: boolean;
}
export type EmpresaDatos = Pick<EmpresaGestionada, 'nombre' | 'codigo' | 'tipo'> & { razon_social?: string | null; domicilio_fiscal?: string | null; direccion_documentos?: string | null; ruc?: string | null; esperado_actualizado_en?: string };
export interface CapacidadesEmpresas { crear: boolean; editar: boolean; cambiar_estado: boolean }
const base = '/api/empresas-gestionadas';
export async function listarEmpresas(soloActivos = false): Promise<EmpresaGestionada[]> {
  return (await api.get(base, { params: { solo_activos: soloActivos } })).data;
}
export async function capacidadesEmpresas(): Promise<CapacidadesEmpresas> {
  return (await api.get(base + '/capacidades')).data;
}
export async function guardarEmpresa(datos: EmpresaDatos, id?: number): Promise<EmpresaGestionada> {
  return (await api.post(`${base}/guardar-con-ruc`, { ...datos, ruc: datos.ruc ?? null, empresa_id: id ?? null })).data;
}
export async function estadoEmpresa(id: number, activo: boolean): Promise<EmpresaGestionada> {
  return (await api.patch(`${base}/${id}/estado`, { activo })).data;
}
