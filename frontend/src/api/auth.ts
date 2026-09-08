import { api } from "./client";

import type {
  LoginRequest,
  LoginResponse,
  Usuario,
} from "../types/auth";

export async function login(
  datos: LoginRequest
): Promise<LoginResponse> {
  const response =
    await api.post<LoginResponse>(
      "/api/auth/login",
      datos
    );

  return response.data;
}

export async function obtenerMiUsuario():
Promise<Usuario> {
  const response =
    await api.get<Usuario>(
      "/api/auth/me"
    );

  return response.data;
}