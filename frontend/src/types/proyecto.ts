import type { Ubicacion } from '../api/ubigeo';

export type TipoProyecto = 'PROYECTO' | 'TORRE' | 'FRENTE' | 'ETAPA';

export interface Proyecto {
  tipo?: TipoProyecto;
  padre_id?: number | null;
  empresa_id?: number | null;
  id: number;
  nombre: string;
  estado: string;
  creado_en: string;
  actualizado_en: string;
  direccion?: string | null;
  ubigeo?: string | null;
  ubicacion?: Ubicacion | null;
  codigo_establecimiento_sunat?: string | null;
  clasificacion_ubicacion?: 'ESTABLECIMIENTO_PROPIO' | 'OBRA_CLIENTE' | 'PUNTO_OPERATIVO' | 'OTRO' | null;  // UAT-008
  punto_recepcion?: string | null;  // UAT-008
}

export interface ProyectoCrear {
  tipo?: TipoProyecto;
  padre_id?: number | null;
  empresa_id?: number;
  nombre: string;
  direccion?: string | null;
  ubigeo?: string | null;
}
