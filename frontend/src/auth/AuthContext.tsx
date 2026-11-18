import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import type {
  ReactNode,
} from "react";
import { invalidarLecturasSesion } from '../api/lecturasSesion';
import { consultarLogoTenant, consultarPerfilTenant } from '../api/tenantPerfil';

import {
  login as loginApi,
  obtenerMiUsuario,
} from "../api/auth";

import type {
  LoginRequest,
  LoginResponse,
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
  establecerSesion: (respuesta: LoginResponse) => void;
  cerrarSesion: () => void;
  actualizarIdentidadTenant: (tenantId: number, nombre: string, tokenEsperado: string) => void;
  logoTenant: string;
  refrescarLogoTenant: (tenantId: number, tokenEsperado: string, tieneLogo: boolean) => void;
  descartarLogoTenant: () => void;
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

  const token = localStorage.getItem(TOKEN_KEY) ?? '';
  const sesionLogo = usuario && token ? `${usuario.id}:${usuario.tenant_id}:${token}` : '';
  const [logo, setLogo] = useState({ sesion: '', url: '', revision: -1 });
  const [cambioLogo, setCambioLogo] = useState({ sesion: '', revision: 0, tieneLogo: true });
  const recursoLogo = useRef<{ controller?: AbortController; url?: string }>({});
  const liberarLogo = useCallback(() => {
    recursoLogo.current.controller?.abort();
    if (recursoLogo.current.url) URL.revokeObjectURL(recursoLogo.current.url);
    recursoLogo.current = {};
  }, []);
  const descartarLogoTenant = useCallback(() => {
    liberarLogo();
    setLogo({ sesion: '', url: '', revision: -1 });
  }, [liberarLogo]);
  const refrescarLogoTenant = useCallback((tenantId: number, tokenEsperado: string, tieneLogo: boolean) => {
    if (usuario?.tenant_id !== tenantId || localStorage.getItem(TOKEN_KEY) !== tokenEsperado) return;
    setCambioLogo(actual => ({ sesion: sesionLogo, revision: actual.revision + 1, tieneLogo }));
  }, [usuario?.tenant_id, sesionLogo]);

  useEffect(() => {
    liberarLogo();
    if (!sesionLogo || (cambioLogo.sesion === sesionLogo && !cambioLogo.tieneLogo)) return;
    const controller = new AbortController();
    recursoLogo.current.controller = controller;
    const consultar = async () => {
      if (cambioLogo.sesion !== sesionLogo) {
        const perfil = await consultarPerfilTenant(controller.signal);
        if (!perfil.tiene_logo) return null;
      }
      return consultarLogoTenant(controller.signal);
    };
    void consultar().then(blob => {
      if (controller.signal.aborted || localStorage.getItem(TOKEN_KEY) !== token) return;
      if (!blob) { setLogo({ sesion: '', url: '', revision: -1 }); return; }
      const url = URL.createObjectURL(blob);
      recursoLogo.current.url = url;
      setLogo({ sesion: sesionLogo, url, revision: cambioLogo.revision });
    }).catch(() => {
      if (!controller.signal.aborted) setLogo({ sesion: '', url: '', revision: -1 });
    });
    return liberarLogo;
  }, [sesionLogo, token, cambioLogo, liberarLogo]);
  // Never render a previous session's URL, even before the effect cleanup runs.
  const logoTenant = logo.sesion === sesionLogo && logo.revision === cambioLogo.revision ? logo.url : '';


  const cerrarSesion =
    useCallback(() => {
      liberarLogo();
      invalidarLecturasSesion();
      localStorage.removeItem(
        TOKEN_KEY
      );

      localStorage.removeItem(
        USER_KEY
      );

      setUsuario(null);
    }, [liberarLogo]);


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

        if (!activo || localStorage.getItem(TOKEN_KEY) !== token) {
          return;
        }

        localStorage.setItem(
          USER_KEY,
          JSON.stringify(actual)
        );

        setUsuario(actual);
      } catch {
        if (activo && localStorage.getItem(TOKEN_KEY) === token) {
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
    establecerSesion(await loginApi(datos));
  }


  /** Guarda una sesión emitida por el servidor (ingreso o cambio de contraseña, que cierra las anteriores). */
  function establecerSesion(
    respuesta: LoginResponse
  ) {
    invalidarLecturasSesion();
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


  const actualizarIdentidadTenant = useCallback((tenantId: number, nombre: string, tokenEsperado: string) => {
    if (localStorage.getItem(TOKEN_KEY) !== tokenEsperado) return;
    invalidarLecturasSesion();
    setUsuario(actual => {
      if (!actual || actual.tenant_id !== tenantId) return actual;
      const siguiente = { ...actual, identidad_tenant: { tenant_id: tenantId, nombre_mostrado: nombre } };
      localStorage.setItem(USER_KEY, JSON.stringify(siguiente));
      return siguiente;
    });
  }, []);

  const value = useMemo(
    () => ({
      usuario,
      cargando,
      autenticado: Boolean(usuario),
      iniciarSesion,
      establecerSesion,
      cerrarSesion,
      actualizarIdentidadTenant,
      logoTenant,
      refrescarLogoTenant,
      descartarLogoTenant,
    }),
    [
      usuario,
      cargando,
      cerrarSesion,
      actualizarIdentidadTenant,
      logoTenant,
      refrescarLogoTenant,
      descartarLogoTenant,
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
