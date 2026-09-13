import {
  useState,
} from "react";

import axios from "axios";

import {
  Navigate,
  useNavigate,
} from "react-router-dom";

import {
  zodResolver,
} from "@hookform/resolvers/zod";

import {
  useForm,
} from "react-hook-form";

import {
  IconLogin,
  IconPassword,
  IconUsuario,
} from "../ui/iconBank";

import {
  z,
} from "zod";

import { useAuth } from "../auth/AuthContext";

import type {
  LoginRequest,
} from "../types/auth";


const schema = z.object({
  username: z
    .string()
    .trim()
    .min(
      3,
      "Ingresa tu usuario."
    ),

  password: z
    .string()
    .min(
      1,
      "Ingresa tu contraseña."
    ),
});


export function LoginPage() {
  const {
    iniciarSesion,
    autenticado,
    cargando,
  } = useAuth();

  const navigate =
    useNavigate();

  const [
    errorApi,
    setErrorApi,
  ] = useState<string | null>(
    null
  );

  const {
    register,
    handleSubmit,
    formState: {
      errors,
      isSubmitting,
    },
  } = useForm<LoginRequest>({
    resolver: zodResolver(
      schema
    ),
    defaultValues: {
      username: "",
      password: "",
    },
  });


  if (
    !cargando &&
    autenticado
  ) {
    return (
      <Navigate
        to="/dashboard"
        replace
      />
    );
  }


  async function onSubmit(
    datos: LoginRequest
  ) {
    setErrorApi(null);

    try {
      await iniciarSesion(
        datos
      );

      navigate(
        "/dashboard",
        {
          replace: true,
        }
      );
    } catch (error) {
      if (
        axios.isAxiosError(
          error
        )
      ) {
        const detail =
          error.response?.data
            ?.detail;

        if (
          typeof detail ===
          "string"
        ) {
          setErrorApi(
            detail
          );
          return;
        }
      }

      setErrorApi(
        "No se pudo iniciar sesión. Verifica tus credenciales."
      );
    }
  }


  return (
    <div className="login-page">
      <div className="login-panel">
        <div className="login-brand">
          <div className="login-brand-badge">
            <img
              src="/brand/rhidroperu-logo.png"
              alt="R-HIDRO PERU"
              className="login-brand-image"
            />
          </div>
        </div>

        <div className="login-copy">
          <span className="eyebrow">
            Sistema integrado
          </span>

          <h1>
            Kardex, EPP y HSE en
            un solo lugar
          </h1>

          <p>
            Control operativo de
            almacén, seguridad,
            trazabilidad y
            cumplimiento.
          </p>
        </div>

        <div className="login-features">
          <div>
            <strong>
              Kardex FIFO
            </strong>
            <span>
              Stock y movimientos
              trazables
            </span>
          </div>

          <div>
            <strong>
              Gestión HSE
            </strong>
            <span>
              EPP, activos,
              inspecciones y MAAR
            </span>
          </div>

          <div>
            <strong>
              Auditoría
            </strong>
            <span>
              Acceso y acciones por
              usuario
            </span>
          </div>
        </div>
      </div>

      <div className="login-form-area">
        <form
          className="login-card"
          onSubmit={handleSubmit(
            onSubmit
          )}
        >
          <div className="login-card-header">
            <span className="eyebrow">
              Acceso seguro
            </span>

            <h2>
              Iniciar sesión
            </h2>

            <p>
              Ingresa con tu cuenta
              de RHIDROPERU.
            </p>
          </div>

          <label className="field">
            <span>
              Usuario
            </span>

            <div className="input-with-icon">
              <IconUsuario
                size={18}
              />

              <input
                autoComplete="username"
                placeholder="Tu usuario"
                {...register(
                  "username"
                )}
              />
            </div>

            {errors.username && (
              <small className="field-error">
                {
                  errors
                    .username
                    .message
                }
              </small>
            )}
          </label>

          <label className="field">
            <span>
              Contraseña
            </span>

            <div className="input-with-icon">
              <IconPassword
                size={18}
              />

              <input
                type="password"
                autoComplete="current-password"
                placeholder="Tu contraseña"
                {...register(
                  "password"
                )}
              />
            </div>

            {errors.password && (
              <small className="field-error">
                {
                  errors
                    .password
                    .message
                }
              </small>
            )}
          </label>

          {errorApi && (
            <div className="form-error">
              {errorApi}
            </div>
          )}

          <button
            className="primary-button"
            type="submit"
            disabled={
              isSubmitting
            }
          >
            <IconLogin size={19} />

            {isSubmitting
              ? "Ingresando..."
              : "Ingresar"}
          </button>

          <p className="login-help">
            Si no puedes acceder,
            solicita la habilitación
            de tu cuenta al
            administrador.
          </p>
        </form>
      </div>
    </div>
  );
}
