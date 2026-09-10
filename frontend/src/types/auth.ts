export type RolUsuario =
  | "ADMIN"
  | "ALMACEN"
  | "HSE"
  | "CONTABILIDAD"
  | "CONSULTA";

export interface Usuario {
  id: number;
  username: string;
  nombre: string;
  email: string | null;
  rol: RolUsuario;
  activo: boolean;
  creado_en: string;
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
