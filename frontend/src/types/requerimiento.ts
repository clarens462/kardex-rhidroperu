
export interface RequerimientoResumen {

  id:number;

  codigo:string;

  fecha:string;

  area_codigo:string;

  area_nombre:string;

  almacen_id:number;

  almacen_codigo:string;

  almacen_nombre:string;

  proyecto_id:number | null;

  proyecto_nombre:string | null;

  solicitante_usuario_id:number | null;

  solicitante_nombre:string | null;

  obra_frente:string | null;

  observacion:string | null;

  estado_actual:string;

  total_items:number;

  creado_en:string;

  actualizado_en:string;

}



export interface Requerimiento
  extends RequerimientoResumen {

  detalles?: {

    id:number;

    producto_id:number;

    producto_codigo:string;

    cantidad:number;

    descripcion_snapshot:string;

    marca_snapshot:string | null;

    unidad_snapshot:string;

    observacion:string | null;

  }[];

  tracker?: {

    id:number;

    tipo_evento:string;

    estado_anterior:string | null;

    estado_nuevo:string | null;

    usuario_id:number | null;

    usuario_nombre:string | null;

    comentario:string | null;

    creado_en:string;

  }[];

}
