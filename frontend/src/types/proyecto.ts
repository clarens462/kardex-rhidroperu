export interface Proyecto {
  id: number;
  nombre: string;
  estado: string;
  creado_en: string;
  actualizado_en: string;
}

export interface ProyectoCrear {
  nombre: string;
}
