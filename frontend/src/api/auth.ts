import { api } from "./client";
import { compartirLectura } from './lecturasSesion';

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
  return compartirLectura('/api/auth/me', async () => (await api.get<Usuario>('/api/auth/me')).data, 0);
}
