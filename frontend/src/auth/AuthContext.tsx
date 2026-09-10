import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import type {
  ReactNode,
} from "react";

import {
  login as loginApi,
  obtenerMiUsuario,
} from "../api/auth";

import type {
  LoginRequest,
  Usuario,
} from "../types/auth";


const TOKEN_KEY = "kardex_access_token";
const USER_KEY = "kardex_usuario";


interface AuthContextValue {
  usuario: Usuario | null;
  cargando: boolean;
  autenticado: boolean;
  iniciarSesion: (
    datos: LoginRequest
  ) => Promise<void>;
  cerrarSesion: () => void;
}


const AuthContext =
  createContext<AuthContextValue | null>(
    null
  );


function leerUsuarioLocal():
Usuario | null {
  const raw = localStorage.getItem(
    USER_KEY
  );

  if (!raw) {
    return null;
  }

  try {
    return JSON.parse(raw) as Usuario;
  } catch {
    localStorage.removeItem(USER_KEY);
    return null;
  }
}


export function AuthProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [usuario, setUsuario] =
    useState<Usuario | null>(
      leerUsuarioLocal
    );

  const [cargando, setCargando] =
    useState(true);


  const cerrarSesion =
    useCallback(() => {
      localStorage.removeItem(
        TOKEN_KEY
      );

      localStorage.removeItem(
        USER_KEY
      );

      setUsuario(null);
    }, []);


  useEffect(() => {
    let activo = true;

    async function validarSesion() {
      const token =
        localStorage.getItem(
          TOKEN_KEY
        );

      if (!token) {
        if (activo) {
          setUsuario(null);
          setCargando(false);
        }

        return;
      }

      try {
        const actual =
          await obtenerMiUsuario();

        if (!activo) {
          return;
        }

        localStorage.setItem(
          USER_KEY,
          JSON.stringify(actual)
        );

        setUsuario(actual);
      } catch {
        if (activo) {
          cerrarSesion();
        }
      } finally {
        if (activo) {
          setCargando(false);
        }
      }
    }

    void validarSesion();

    return () => {
      activo = false;
    };
  }, [cerrarSesion]);


  async function iniciarSesion(
    datos: LoginRequest
  ) {
    const respuesta =
      await loginApi(datos);

    localStorage.setItem(
      TOKEN_KEY,
      respuesta.access_token
    );

    localStorage.setItem(
      USER_KEY,
      JSON.stringify(
        respuesta.usuario
      )
    );

    setUsuario(
      respuesta.usuario
    );
  }


  const value = useMemo(
    () => ({
      usuario,
      cargando,
      autenticado: Boolean(usuario),
      iniciarSesion,
      cerrarSesion,
    }),
    [
      usuario,
      cargando,
      cerrarSesion,
    ]
  );


  return (
    <AuthContext.Provider
      value={value}
    >
      {children}
    </AuthContext.Provider>
  );
}


export function useAuth() {
  const context =
    useContext(AuthContext);

  if (!context) {
    throw new Error(
      "useAuth debe usarse dentro de AuthProvider"
    );
  }

  return context;
}
