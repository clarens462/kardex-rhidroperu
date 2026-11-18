export type RolUsuario =
  | "ADMIN"
  | "ALMACEN"
  | "HSE"
  | "CONTABILIDAD"
  | "CONSULTA"
  | "PROVEEDOR";

export interface IdentidadTenant {
  tenant_id: number;
  nombre_mostrado: string;
}

export interface Usuario {
  id: number;
  username: string;
  nombre: string;
  email: string | null;
  rol: RolUsuario;
  tenant_id: number | null;
  identidad_tenant?: IdentidadTenant | null;
  area_organizacional_id: number | null;
  rol_id: number | null;
  proveedor_id: number | null;
  activo: boolean;
  creado_en: string;
  debe_cambiar_clave?: boolean;
}

export interface LoginRequest {
  username: string;
  password: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  usuario: Usuario;
}
