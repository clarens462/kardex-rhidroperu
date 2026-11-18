import {
  Navigate,
  Outlet,
} from "react-router-dom";

import { ErpState } from "./erp/ErpFeedback";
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
      <div className="screen-center"><ErpState kind="loading" title="Validando sesión…" description="Comprobando tu acceso al sistema." /></div>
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

  // Contraseña temporal: nada más hasta cambiarla (el servidor también lo exige en cada solicitud).
  if (usuario.debe_cambiar_clave) {
    return <Navigate to="/cambiar-clave" replace />;
  }

  // Suppliers never render the internal ERP shell, including direct deep links.
  if (usuario.rol === 'PROVEEDOR' && !roles?.includes('PROVEEDOR')) {
    return <Navigate to="/proveedor" replace />;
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
