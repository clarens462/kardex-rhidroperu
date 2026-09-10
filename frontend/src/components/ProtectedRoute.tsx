import {
  Navigate,
  Outlet,
} from "react-router-dom";

import { useAuth } from "../auth/AuthContext";

import type {
  RolUsuario,
} from "../types/auth";


interface ProtectedRouteProps {
  roles?: RolUsuario[];
}


export function ProtectedRoute({
  roles,
}: ProtectedRouteProps) {
  const {
    usuario,
    cargando,
    autenticado,
  } = useAuth();

  if (cargando) {
    return (
      <div className="screen-center">
        <div className="loader" />
        <p>Validando sesión...</p>
      </div>
    );
  }

  if (!autenticado || !usuario) {
    return (
      <Navigate
        to="/login"
        replace
      />
    );
  }

  if (
    roles &&
    !roles.includes(usuario.rol)
  ) {
    return (
      <Navigate
        to="/dashboard"
        replace
      />
    );
  }

  return <Outlet />;
}
