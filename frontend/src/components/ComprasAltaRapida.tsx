import {
  IconCerrar,
} from "../ui/iconBank";

import {
  useEffect,
  useState,
} from "react";

import type {
  FormEvent,
} from "react";

import {
  crearProductoCompra,
  crearProveedorCompra,
} from "../api/compras";

import type {
  CompraProducto,
  CompraProveedor,
} from "../types/compra";

import "./ComprasAltaRapida.css";


function mensajeError(
  error: unknown,
): string {
  if (
    typeof error === "object" &&
    error !== null &&
    "response" in error
  ) {
    const response = (
      error as {
        response?: {
          data?: {
            detail?: unknown;
          };
        };
      }
    ).response;

    const detail =
      response?.data?.detail;

    if (typeof detail === "string") {
      return detail;
    }

    if (Array.isArray(detail)) {
      return detail
        .map((item) => {
          if (
            typeof item === "object" &&
            item !== null &&
            "msg" in item
          ) {
            return String(
              (
                item as {
                  msg: unknown;
                }
              ).msg,
            );
          }

          return String(item);
        })
        .join(". ");
    }
  }

  return "No se pudo guardar el registro.";
}


interface ProveedorProps {
  abierto: boolean;
  onCerrar: () => void;
  onCreado: (
    proveedor: CompraProveedor,
  ) => void;
}


export function NuevoProveedorModal({
  abierto,
  onCerrar,
  onCreado,
}: ProveedorProps) {
  const [
    razonSocial,
    setRazonSocial,
  ] = useState("");

  const [ruc, setRuc] =
    useState("");

  const [guardando, setGuardando] =
    useState(false);

  const [error, setError] =
    useState<string | null>(null);


  useEffect(() => {
    if (abierto) {
      setRazonSocial("");
      setRuc("");
      setError(null);
    }
  }, [abierto]);


  if (!abierto) {
    return null;
  }


  const guardar = async (
    event: FormEvent,
  ) => {
    event.preventDefault();

    setError(null);

    const razon =
      razonSocial.trim();

    const rucLimpio =
      ruc.trim();

    if (razon.length < 2) {
      setError(
        "Ingresa la razón social.",
      );

      return;
    }

    if (
      rucLimpio &&
      !/^[0-9]{11}$/.test(
        rucLimpio,
      )
    ) {
      setError(
        "El RUC debe tener exactamente 11 dígitos.",
      );

      return;
    }

    setGuardando(true);

    try {
      const proveedor =
        await crearProveedorCompra({
          razon_social: razon,
          ruc:
            rucLimpio || null,
        });

      onCreado(proveedor);
      onCerrar();

    } catch (e) {
      setError(
        mensajeError(e),
      );

    } finally {
      setGuardando(false);
    }
  };


  return (
    <div
      className="compras-modal-backdrop"
      onMouseDown={onCerrar}
    >
      <div
        className="compras-modal"
        role="dialog"
        aria-modal="true"
        aria-label="Nuevo proveedor"
        onMouseDown={(event) =>
          event.stopPropagation()
        }
      >
        <div className="compras-modal-head">
          <div>
            <strong>
              Nuevo proveedor
            </strong>

            <span>
              Agregar al catálogo de compras
            </span>
          </div>

          <button
            type="button"
            onClick={onCerrar}
            aria-label="Cerrar"
          >
            <IconCerrar size={18} />
          </button>
        </div>

        <form onSubmit={guardar}>
          <label>
            <span>
              Razón social *
            </span>

            <input
              autoFocus
              type="text"
              value={razonSocial}
              maxLength={200}
              onChange={(event) =>
                setRazonSocial(
                  event.target.value,
                )
              }
              placeholder="Ej. Proveedor Industrial S.A.C."
            />
          </label>

          <label>
            <span>RUC</span>

            <input
              type="text"
              inputMode="numeric"
              value={ruc}
              maxLength={11}
              onChange={(event) =>
                setRuc(
                  event.target.value
                    .replace(
                      /[^0-9]/g,
                      "",
                    ),
                )
              }
              placeholder="11 dígitos"
            />

            <small>
              Opcional si el proveedor no cuenta con RUC.
            </small>
          </label>

          {error && (
            <div className="compras-modal-error">
              {error}
            </div>
          )}

          <div className="compras-modal-actions">
            <button
              type="button"
              className="secondary"
              onClick={onCerrar}
              disabled={guardando}
            >
              Cancelar
            </button>

            <button
              type="submit"
              className="primary"
              disabled={guardando}
            >
              {guardando
                ? "Guardando..."
                : "Guardar proveedor"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}


interface ProductoProps {
  abierto: boolean;
  unidades: string[];
  onCerrar: () => void;
  onCreado: (
    producto: CompraProducto,
  ) => void;
}


export function NuevoProductoModal({
  abierto,
  unidades,
  onCerrar,
  onCreado,
}: ProductoProps) {
  const [codigo, setCodigo] =
    useState("");

  const [
    descripcion,
    setDescripcion,
  ] = useState("");

  const [marca, setMarca] =
    useState("");

  const [unidad, setUnidad] =
    useState("");

  const [guardando, setGuardando] =
    useState(false);

  const [error, setError] =
    useState<string | null>(null);


  useEffect(() => {
    if (abierto) {
      setCodigo("");
      setDescripcion("");
      setMarca("");

      const unidadInicial =
        unidades.find(
          (item) =>
            item.toUpperCase() ===
            "UND",
        ) ||
        unidades[0] ||
        "";

      setUnidad(
        unidadInicial,
      );

      setError(null);
    }
  }, [abierto, unidades]);


  if (!abierto) {
    return null;
  }


  const guardar = async (
    event: FormEvent,
  ) => {
    event.preventDefault();

    setError(null);

    const codigoLimpio =
      codigo.trim();

    const descripcionLimpia =
      descripcion.trim();

    const unidadLimpia =
      unidad.trim();

    if (!codigoLimpio) {
      setError(
        "Ingresa el código del producto.",
      );

      return;
    }

    if (
      descripcionLimpia.length < 2
    ) {
      setError(
        "Ingresa la descripción del producto.",
      );

      return;
    }

    if (!unidadLimpia) {
      setError(
        "Ingresa la unidad de medida.",
      );

      return;
    }

    setGuardando(true);

    try {
      const producto =
        await crearProductoCompra({
          codigo: codigoLimpio,
          descripcion:
            descripcionLimpia,
          marca:
            marca.trim() ||
            null,
          unidad:
            unidadLimpia,
        });

      onCreado(producto);
      onCerrar();

    } catch (e) {
      setError(
        mensajeError(e),
      );

    } finally {
      setGuardando(false);
    }
  };


  return (
    <div
      className="compras-modal-backdrop"
      onMouseDown={onCerrar}
    >
      <div
        className="compras-modal"
        role="dialog"
        aria-modal="true"
        aria-label="Nuevo producto"
        onMouseDown={(event) =>
          event.stopPropagation()
        }
      >
        <div className="compras-modal-head">
          <div>
            <strong>
              Nuevo producto
            </strong>

            <span>
              Se creará con stock inicial 0
            </span>
          </div>

          <button
            type="button"
            onClick={onCerrar}
            aria-label="Cerrar"
          >
            <IconCerrar size={18} />
          </button>
        </div>

        <form onSubmit={guardar}>
          <div className="compras-modal-grid">
            <label>
              <span>
                Código *
              </span>

              <input
                autoFocus
                type="text"
                value={codigo}
                maxLength={50}
                onChange={(event) =>
                  setCodigo(
                    event.target.value,
                  )
                }
                placeholder="Código interno"
              />
            </label>

            <label>
              <span>
                Unidad *
              </span>

              <select
                value={unidad}
                onChange={(event) =>
                  setUnidad(
                    event.target.value,
                  )
                }
                disabled={
                  unidades.length === 0
                }
              >
                {unidades.length === 0 ? (
                  <option value="">
                    Sin unidades registradas
                  </option>
                ) : (
                  unidades.map(
                    (item) => (
                      <option
                        key={item}
                        value={item}
                      >
                        {item}
                      </option>
                    ),
                  )
                )}
              </select>
            </label>
          </div>

          <label>
            <span>
              Descripción *
            </span>

            <input
              type="text"
              value={descripcion}
              maxLength={300}
              onChange={(event) =>
                setDescripcion(
                  event.target.value,
                )
              }
              placeholder="Descripción del producto"
            />
          </label>

          <label>
            <span>Marca</span>

            <input
              type="text"
              value={marca}
              maxLength={100}
              onChange={(event) =>
                setMarca(
                  event.target.value,
                )
              }
              placeholder="Opcional"
            />
          </label>

          {error && (
            <div className="compras-modal-error">
              {error}
            </div>
          )}

          <div className="compras-modal-actions">
            <button
              type="button"
              className="secondary"
              onClick={onCerrar}
              disabled={guardando}
            >
              Cancelar
            </button>

            <button
              type="submit"
              className="primary"
              disabled={guardando}
            >
              {guardando
                ? "Guardando..."
                : "Guardar producto"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
