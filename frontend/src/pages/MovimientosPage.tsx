import {
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import axios from "axios";

import {
  ChevronLeft,
  ChevronRight,
  FilterX,
  History,
  RefreshCw,
  Search,
  X,
} from "lucide-react";

import {
  listarMovimientos,
  listarProveedoresMovimiento,
} from "../api/movimientos";


import {
  anularMovimiento,
} from "../api/anulaciones";

import {
  listarProyectos,
} from "../api/proyectos";

import type {
  MovimientoFiltros,
  MovimientoListado,
  MovimientoProveedor,
} from "../types/movimiento";

import type {
  Proyecto,
} from "../types/proyecto";

import "./MovimientosPage.css";


const LIMITE = 20;


function normalizarBusqueda(
  valor: string,
): string {
  return valor
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLocaleLowerCase("es-PE");
}


function formatearFecha(
  fecha: string,
): string {
  if (!fecha) {
    return "?";
  }

  const partes = fecha.split("-");

  if (partes.length === 3) {
    return `${partes[2]}/${partes[1]}/${partes[0]}`;
  }

  return fecha;
}


function formatearNumero(
  valor: number | string,
): string {
  const numero = Number(valor);

  if (!Number.isFinite(numero)) {
    return String(valor ?? "0");
  }

  return new Intl.NumberFormat(
    "es-PE",
    {
      minimumFractionDigits: 0,
      maximumFractionDigits: 2,
    },
  ).format(numero);
}


function formatearMoneda(
  valor: number | string | null | undefined,
): string {
  if (
    valor === null ||
    valor === undefined ||
    valor === ""
  ) {
    return "—";
  }

  const numero = Number(valor);

  if (!Number.isFinite(numero)) {
    return "—";
  }

  return new Intl.NumberFormat(
    "es-PE",
    {
      style: "currency",
      currency: "PEN",
      minimumFractionDigits: 2,
    },
  ).format(numero);
}


function etiquetaTipo(
  tipo: string,
): string {
  return tipo
    .replaceAll("_", " ")
    .toLowerCase()
    .replace(
      /(^|\s)\S/g,
      (texto) => texto.toUpperCase(),
    );
}


function mensajeError(
  error: unknown,
): string {
  if (
    axios.isAxiosError(error) &&
    error.response?.data
  ) {
    const detail =
      error.response.data.detail;

    if (typeof detail === "string") {
      return detail;
    }
  }

  if (error instanceof Error) {
    return error.message;
  }

  return (
    "No se pudo cargar el historial " +
    "de movimientos."
  );
}


export function MovimientosPage() {
  const [
    datos,
    setDatos,
  ] = useState<MovimientoListado>({
    total: 0,
    pagina: 1,
    limite: LIMITE,
    items: [],
  });

  const [
    cargando,
    setCargando,
  ] = useState(true);

  const [
    error,
    setError,
  ] = useState<string | null>(
    null,
  );

  const [
    buscar,
    setBuscar,
  ] = useState("");

  const [
    proyectos,
    setProyectos,
  ] = useState<Proyecto[]>([]);

  const [
    busquedaProyecto,
    setBusquedaProyecto,
  ] = useState("");

  const [
    proyectoSeleccionado,
    setProyectoSeleccionado,
  ] = useState<Proyecto | null>(
    null,
  );

  const [
    mostrarOpcionesProyecto,
    setMostrarOpcionesProyecto,
  ] = useState(false);

  const [
    cargandoProyectos,
    setCargandoProyectos,
  ] = useState(false);

  const [
    errorProyecto,
    setErrorProyecto,
  ] = useState<string | null>(
    null,
  );


  const [
    proveedores,
    setProveedores,
  ] = useState<MovimientoProveedor[]>([]);

  const [
    busquedaProveedor,
    setBusquedaProveedor,
  ] = useState("");

  const [
    proveedorSeleccionado,
    setProveedorSeleccionado,
  ] = useState<MovimientoProveedor | null>(
    null,
  );

  const [
    mostrarOpcionesProveedor,
    setMostrarOpcionesProveedor,
  ] = useState(false);

  const [
    cargandoProveedores,
    setCargandoProveedores,
  ] = useState(false);

  const [
    errorProveedor,
    setErrorProveedor,
  ] = useState<string | null>(
    null,
  );


  const [
    tipo,
    setTipo,
  ] = useState("");

  const [
    fechaDesde,
    setFechaDesde,
  ] = useState("");

  const [
    fechaHasta,
    setFechaHasta,
  ] = useState("");

  const [
    filtros,
    setFiltros,
  ] = useState<MovimientoFiltros>({
    pagina: 1,
    limite: LIMITE,
  });

  const [
    version,
    setVersion,
  ] = useState(0);


  const [
    movimientoAnular,
    setMovimientoAnular,
  ] = useState<number | null>(null);


  const [
    motivoAnulacion,
    setMotivoAnulacion,
  ] = useState("");



  async function ejecutarAnulacion() {

    if (!movimientoAnular) {
      return;
    }

    if (!motivoAnulacion.trim()) {
      setError(
        "Debe ingresar un motivo de anulación."
      );
      return;
    }

    try {

      await anularMovimiento(
        movimientoAnular,
        motivoAnulacion.trim(),
      );

      setMovimientoAnular(null);

      setMotivoAnulacion("");

      setVersion(
        (valor) => valor + 1
      );

    } catch (err) {

      setError(
        mensajeError(err)
      );

    }
  }


  const cargar = useCallback(
    async (
      signal?: AbortSignal,
    ) => {
      setCargando(true);
      setError(null);

      try {
        const respuesta =
          await listarMovimientos(
            filtros,
            signal,
          );

        setDatos(respuesta);
      } catch (err) {
        if (
          axios.isAxiosError(err) &&
          err.code === "ERR_CANCELED"
        ) {
          return;
        }

        setError(
          mensajeError(err),
        );
      } finally {
        if (!signal?.aborted) {
          setCargando(false);
        }
      }
    },
    [
      filtros,
      version,
    ],
  );


  useEffect(() => {
    let activo = true;

    setCargandoProyectos(true);

    void listarProyectos({
      soloActivos: false,
    })
      .then((respuesta) => {
        if (!activo) {
          return;
        }

        setProyectos(respuesta);
      })
      .catch(() => {
        if (!activo) {
          return;
        }

        setErrorProyecto(
          "No se pudo cargar el catálogo de proyectos.",
        );
      })
      .finally(() => {
        if (activo) {
          setCargandoProyectos(false);
        }
      });

    return () => {
      activo = false;
    };
  }, []);


  useEffect(() => {
    let activo = true;

    setCargandoProveedores(true);

    void listarProveedoresMovimiento()
      .then((respuesta) => {
        if (!activo) {
          return;
        }

        setProveedores(respuesta);
      })
      .catch(() => {
        if (!activo) {
          return;
        }

        setErrorProveedor(
          "No se pudo cargar el catálogo de proveedores.",
        );
      })
      .finally(() => {
        if (activo) {
          setCargandoProveedores(false);
        }
      });

    return () => {
      activo = false;
    };
  }, []);


  useEffect(() => {
    const controller =
      new AbortController();

    void cargar(
      controller.signal,
    );

    return () => {
      controller.abort();
    };
  }, [cargar]);


  const totalPaginas =
    useMemo(
      () =>
        Math.max(
          1,
          Math.ceil(
            datos.total /
            (datos.limite || LIMITE),
          ),
        ),
      [
        datos.total,
        datos.limite,
      ],
    );


  const proyectosFiltrados =
    useMemo(() => {
      const termino =
        normalizarBusqueda(
          busquedaProyecto.trim(),
        );

      const lista =
        termino
          ? proyectos.filter(
              (proyecto) =>
                normalizarBusqueda(
                  proyecto.nombre,
                ).includes(termino),
            )
          : proyectos;

      return lista.slice(0, 10);
    }, [
      proyectos,
      busquedaProyecto,
    ]);


  const proveedoresFiltrados =
    useMemo(() => {
      const termino =
        normalizarBusqueda(
          busquedaProveedor.trim(),
        );

      const lista =
        termino
          ? proveedores.filter(
              (proveedor) =>
                normalizarBusqueda(
                  proveedor.razon_social,
                ).includes(termino),
            )
          : proveedores;

      return lista.slice(0, 10);
    }, [
      proveedores,
      busquedaProveedor,
    ]);


  function aplicarFiltros(
    event:
      React.FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    setErrorProyecto(null);

    if (
      busquedaProyecto.trim() &&
      !proyectoSeleccionado
    ) {
      setErrorProyecto(
        "Selecciona un proyecto válido de la lista.",
      );

      setMostrarOpcionesProyecto(true);
      return;
    }

    if (
      busquedaProveedor.trim() &&
      !proveedorSeleccionado
    ) {
      setErrorProveedor(
        "Selecciona un proveedor válido de la lista.",
      );

      setMostrarOpcionesProveedor(true);
      return;
    }

    setFiltros({
      buscar:
        buscar.trim() ||
        undefined,

      tipo:
        tipo ||
        undefined,

      proyecto_id:
        proyectoSeleccionado?.id,

      proveedor_id:
        proveedorSeleccionado?.id,



      fecha_desde:
        fechaDesde ||
        undefined,

      fecha_hasta:
        fechaHasta ||
        undefined,

      pagina: 1,
      limite: LIMITE,
    });
  }


  function limpiarFiltros() {
    setBuscar("");
    setTipo("");

    setBusquedaProyecto("");
    setProyectoSeleccionado(null);
    setMostrarOpcionesProyecto(false);
    setErrorProyecto(null);

    setBusquedaProveedor("");
    setProveedorSeleccionado(null);
    setMostrarOpcionesProveedor(false);
    setErrorProveedor(null);
    setFechaDesde("");
    setFechaHasta("");

    setFiltros({
      pagina: 1,
      limite: LIMITE,
    });
  }


  function irPagina(
    pagina: number,
  ) {
    if (
      pagina < 1 ||
      pagina > totalPaginas ||
      pagina === datos.pagina
    ) {
      return;
    }

    setFiltros(
      (actual) => ({
        ...actual,
        pagina,
        limite: LIMITE,
      }),
    );
  }


  return (
    <section className="movimientos-page">
      <header className="movimientos-header">
        <div className="movimientos-title-group">
          <div className="movimientos-title-icon">
            <History size={23} />
          </div>

          <div>
            <h1>
              Movimientos
            </h1>

            <p>
              Historial trazable por producto.
              Cada fila representa una línea de movimiento.
            </p>
          </div>
        </div>

        <button
          className="movimientos-refresh"
          type="button"
          disabled={cargando}
          onClick={() =>
            setVersion(
              (actual) =>
                actual + 1,
            )
          }
        >
          <RefreshCw
            size={17}
            className={
              cargando
                ? "movimientos-spin"
                : undefined
            }
          />

          Actualizar
        </button>
      </header>


      <form
        className="movimientos-filters"
        onSubmit={aplicarFiltros}
      >
        <div className="movimientos-search">
          <Search size={18} />

          <input
            type="search"
            value={buscar}
            placeholder={
              "Documento, código, producto, marca o usuario"
            }
            onChange={(event) =>
              setBuscar(
                event.target.value,
              )
            }
          />
        </div>

        <div className="movimientos-project-filter">
          <div
            className={
              errorProyecto
                ? "movimientos-project-input has-error"
                : "movimientos-project-input"
            }
          >
            <Search size={17} />

            <input
              type="text"
              value={busquedaProyecto}
              placeholder="Seleccionar proyecto"
              aria-label="Proyecto"
              autoComplete="off"
              onFocus={() =>
                setMostrarOpcionesProyecto(
                  true,
                )
              }
              onBlur={() => {
                window.setTimeout(
                  () =>
                    setMostrarOpcionesProyecto(
                      false,
                    ),
                  150,
                );
              }}
              onChange={(event) => {
                setBusquedaProyecto(
                  event.target.value,
                );

                setProyectoSeleccionado(
                  null,
                );

                setErrorProyecto(null);
                setMostrarOpcionesProyecto(
                  true,
                );
              }}
            />

            {busquedaProyecto && (
              <button
                type="button"
                className="movimientos-project-clear"
                aria-label="Quitar proyecto"
                onMouseDown={(event) =>
                  event.preventDefault()
                }
                onClick={() => {
                  setBusquedaProyecto("");
                  setProyectoSeleccionado(
                    null,
                  );
                  setErrorProyecto(null);
                  setMostrarOpcionesProyecto(
                    true,
                  );
                }}
              >
                <X size={14} />
              </button>
            )}
          </div>

          {mostrarOpcionesProyecto && (
            <div className="movimientos-project-options">
              {cargandoProyectos ? (
                <div className="movimientos-project-message">
                  Cargando proyectos...
                </div>
              ) : proyectosFiltrados.length === 0 ? (
                <div className="movimientos-project-message">
                  No existe un proyecto con ese nombre.
                </div>
              ) : (
                proyectosFiltrados.map(
                  (proyecto) => (
                    <button
                      type="button"
                      key={proyecto.id}
                      className={
                        proyectoSeleccionado?.id ===
                        proyecto.id
                          ? "selected"
                          : undefined
                      }
                      onMouseDown={(event) =>
                        event.preventDefault()
                      }
                      onClick={() => {
                        setProyectoSeleccionado(
                          proyecto,
                        );

                        setBusquedaProyecto(
                          proyecto.nombre,
                        );

                        setErrorProyecto(null);

                        setMostrarOpcionesProyecto(
                          false,
                        );
                      }}
                    >
                      <span>
                        {proyecto.nombre}
                      </span>

                      <small>
                        {proyecto.estado}
                      </small>
                    </button>
                  ),
                )
              )}
            </div>
          )}

          {errorProyecto && (
            <small className="movimientos-project-error">
              {errorProyecto}
            </small>
          )}
        </div>

        <div className="movimientos-supplier-filter">
          <div
            className={
              errorProveedor
                ? "movimientos-supplier-input has-error"
                : "movimientos-supplier-input"
            }
          >
            <Search size={17} />

            <input
              type="text"
              value={busquedaProveedor}
              placeholder="Seleccionar proveedor"
              aria-label="Proveedor"
              autoComplete="off"
              onFocus={() => {
                setMostrarOpcionesProveedor(
                  true,
                );

                setMostrarOpcionesProyecto(
                  false,
                );
              }}
              onBlur={() => {
                window.setTimeout(
                  () =>
                    setMostrarOpcionesProveedor(
                      false,
                    ),
                  150,
                );
              }}
              onChange={(event) => {
                setBusquedaProveedor(
                  event.target.value,
                );

                setProveedorSeleccionado(
                  null,
                );

                setErrorProveedor(null);

                setMostrarOpcionesProveedor(
                  true,
                );
              }}
            />

            {busquedaProveedor && (
              <button
                type="button"
                className="movimientos-supplier-clear"
                aria-label="Quitar proveedor"
                onMouseDown={(event) =>
                  event.preventDefault()
                }
                onClick={() => {
                  setBusquedaProveedor("");
                  setProveedorSeleccionado(
                    null,
                  );
                  setErrorProveedor(null);
                  setMostrarOpcionesProveedor(
                    true,
                  );
                }}
              >
                <X size={14} />
              </button>
            )}
          </div>

          {mostrarOpcionesProveedor && (
            <div className="movimientos-supplier-options">
              {cargandoProveedores ? (
                <div className="movimientos-supplier-message">
                  Cargando proveedores...
                </div>
              ) : proveedoresFiltrados.length === 0 ? (
                <div className="movimientos-supplier-message">
                  No existe un proveedor con ese nombre.
                </div>
              ) : (
                proveedoresFiltrados.map(
                  (proveedor) => (
                    <button
                      type="button"
                      key={proveedor.id}
                      className={
                        proveedorSeleccionado?.id ===
                        proveedor.id
                          ? "selected"
                          : undefined
                      }
                      onMouseDown={(event) =>
                        event.preventDefault()
                      }
                      onClick={() => {
                        setProveedorSeleccionado(
                          proveedor,
                        );

                        setBusquedaProveedor(
                          proveedor.razon_social,
                        );

                        setErrorProveedor(null);

                        setMostrarOpcionesProveedor(
                          false,
                        );
                      }}
                    >
                      <span>
                        {proveedor.razon_social}
                      </span>

                      <small>
                        {proveedor.estado}
                      </small>
                    </button>
                  ),
                )
              )}
            </div>
          )}

          {errorProveedor && (
            <small className="movimientos-supplier-error">
              {errorProveedor}
            </small>
          )}
        </div>

        <select
          value={tipo}
          aria-label="Tipo de movimiento"
          onChange={(event) =>
            setTipo(
              event.target.value,
            )
          }
        >
          <option value="">
            Todos los tipos
          </option>

          <option value="COMPRA">
            Compra
          </option>

          <option value="ENTREGA">
            Entrega
          </option>

          <option value="DEVOLUCION">
            Devolución
          </option>

          <option value="AJUSTE_POSITIVO">
            Ajuste positivo
          </option>

          <option value="AJUSTE_NEGATIVO">
            Ajuste negativo
          </option>
        </select>

        <label className="movimientos-date">
          <span>
            Desde
          </span>

          <input
            type="date"
            value={fechaDesde}
            onChange={(event) =>
              setFechaDesde(
                event.target.value,
              )
            }
          />
        </label>

        <label className="movimientos-date">
          <span>
            Hasta
          </span>

          <input
            type="date"
            value={fechaHasta}
            onChange={(event) =>
              setFechaHasta(
                event.target.value,
              )
            }
          />
        </label>

        <button
          className="movimientos-filter-button primary"
          type="submit"
        >
          <Search size={16} />
          Buscar
        </button>

        <button
          className="movimientos-filter-button secondary"
          type="button"
          onClick={limpiarFiltros}
        >
          <FilterX size={16} />
          Limpiar
        </button>
      </form>


      <div className="movimientos-summary">
        <div>
          <span>
            Registros de movimiento
          </span>

          <strong>
            {datos.total}
          </strong>
        </div>

        <p>
          Página {datos.pagina} de{" "}
          {totalPaginas}
        </p>
      </div>


      {error && (
        <div
          className="movimientos-alert"
          role="alert"
        >
          <strong>
            No se pudo cargar Movimientos.
          </strong>

          <span>
            {error}
          </span>

          <button
            type="button"
            onClick={() =>
              setVersion(
                (actual) =>
                  actual + 1,
              )
            }
          >
            Reintentar
          </button>
        </div>
      )}


      <div className="movimientos-table-card">
        <div className="movimientos-table-scroll">
          <table
            className="movimientos-table"
            style={{ minWidth: "1550px" }}
          >
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Tipo</th>
                <th>Almacén</th>
                <th>Documento</th>
                <th>Proyecto / proveedor</th>
                <th>Usuario</th>
                <th style={{ minWidth: "105px" }}>
                  Código
                </th>
                <th style={{ minWidth: "260px" }}>
                  Producto
                </th>
                <th>Unidad</th>
                <th className="numeric">
                  Cantidad
                </th>
                <th className="numeric">
                  Costo unitario
                </th>
                <th className="numeric">
                  Costo total
                </th>
                <th>
                  Acción
                </th>
              </tr>
            </thead>

            <tbody>
              {cargando ? (
                <tr>
                  <td
                    colSpan={13}
                    className="movimientos-empty"
                  >
                    <RefreshCw
                      className="movimientos-spin"
                      size={22}
                    />
                    Cargando movimientos...
                  </td>
                </tr>
              ) : datos.items.length === 0 ? (
                <tr>
                  <td
                    colSpan={13}
                    className="movimientos-empty"
                  >
                    No se encontraron movimientos
                    con los filtros seleccionados.
                  </td>
                </tr>
              ) : (
                datos.items.map(
                  (movimiento) => {
                    const documento =
                      [
                        movimiento.tipo_documento,
                        movimiento.numero_documento,
                      ]
                        .filter(Boolean)
                        .join(" ");

                    const tercero =
                      movimiento.proyecto ||
                      movimiento.proveedor ||
                      "—";

                    const usuarioRaw =
                      movimiento.usuario_nombre ||
                      movimiento.usuario;

                    const usuarioLimpio =
                      usuarioRaw?.trim() || "";

                    const usuarioValido =
                      Boolean(
                        usuarioLimpio &&
                        usuarioLimpio !== "?" &&
                        usuarioLimpio !== "-" &&
                        usuarioLimpio !== "—"
                      );

                    const usuario =
                      usuarioValido
                        ? usuarioLimpio
                        : "Sin usuario registrado";

                    const esHistorico =
                      usuarioValido &&
                      !movimiento.usuario_rol;

                    const etiquetaUsuario =
                      movimiento.usuario_rol ||
                      (esHistorico
                        ? "Histórico"
                        : null);

                    return (
                      <tr
                        key={movimiento.detalle_id}
                      >
                        <td>
                          <span className="movimientos-date-value">
                            {formatearFecha(
                              movimiento.fecha,
                            )}
                          </span>
                          <small>
                            Mov. #{movimiento.id}
                          </small>
                        </td>

                        <td>
                          <span
                            className={
                              "movimientos-type " +
                              movimiento.tipo
                                .toLowerCase()
                                .replaceAll(
                                  "_",
                                  "-",
                                )
                            }
                          >
                            {etiquetaTipo(
                              movimiento.tipo,
                            )}
                          </span>
                        </td>

                        <td>
                          <strong className="movimientos-warehouse-code">
                            {movimiento.almacen_codigo}
                          </strong>
                          <small>
                            {movimiento.almacen_nombre}
                          </small>
                        </td>

                        <td>
                          {documento || "—"}
                        </td>

                        <td>
                          {tercero}
                        </td>

                        <td>
                          <span>
                            {usuario}
                          </span>
                          {etiquetaUsuario && (
                            <small>
                              {etiquetaUsuario}
                            </small>
                          )}
                        </td>

                        <td>
                          <strong>
                            {movimiento.codigo}
                          </strong>
                        </td>

                        <td>
                          <span>
                            {movimiento.descripcion}
                          </span>
                          {movimiento.marca && (
                            <small>
                              {movimiento.marca}
                            </small>
                          )}
                        </td>

                        <td>
                          {movimiento.unidad}
                        </td>

                        <td className="numeric">
                          {formatearNumero(
                            movimiento.cantidad,
                          )}
                        </td>

                        <td className="numeric money">
                          {formatearMoneda(
                            movimiento.costo_unitario,
                          )}
                        </td>

                        <td className="numeric money">
                          {formatearMoneda(
                            movimiento.costo_total,
                          )}
                        </td>

                        <td>
                          {movimiento.estado?.trim().toUpperCase() === "CONFIRMADO" ? (
                            <button
                              type="button"
                              className="movimientos-action-button danger"
                              onClick={() =>
                                setMovimientoAnular(
                                  movimiento.id,
                                )
                              }
                            >
                              Anular
                            </button>
                          ) : (
                            <span className="movimientos-status-anulado">
                              {movimiento.estado}
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  },
                )
              )}
            </tbody>
          </table>
        </div>

        <footer className="movimientos-pagination">
          <span>
            Mostrando{" "}
            {datos.items.length} de{" "}
            {datos.total} registros
          </span>

          <div>
            <button
              type="button"
              aria-label="Página anterior"
              disabled={
                cargando ||
                datos.pagina <= 1
              }
              onClick={() =>
                irPagina(
                  datos.pagina - 1,
                )
              }
            >
              <ChevronLeft size={17} />
              Anterior
            </button>

            <strong>
              {datos.pagina} /{" "}
              {totalPaginas}
            </strong>

            <button
              type="button"
              aria-label="Página siguiente"
              disabled={
                cargando ||
                datos.pagina >=
                  totalPaginas
              }
              onClick={() =>
                irPagina(
                  datos.pagina + 1,
                )
              }
            >
              Siguiente
              <ChevronRight size={17} />
            </button>
          </div>
        </footer>
      </div>


      {movimientoAnular && (
        <div className="movimientos-modal-overlay">

          <div className="movimientos-modal">

            <div className="movimientos-modal-header">
              <h3>
                Anular movimiento #{movimientoAnular}
              </h3>
            </div>

            <div className="movimientos-modal-body">

              <p>
                Esta acción revertirá el movimiento seleccionado.
              </p>

              <textarea
                className="movimientos-modal-textarea"
                value={motivoAnulacion}
                onChange={(e) =>
                  setMotivoAnulacion(
                    e.target.value
                  )
                }
                placeholder="Motivo de anulación"
              />

            </div>

            <div className="movimientos-modal-actions">

              <button
                type="button"
                className="movimientos-modal-button secondary"
                onClick={() => {
                  setMovimientoAnular(null);
                  setMotivoAnulacion("");
                }}
              >
                Cancelar
              </button>

              <button
                type="button"
                className="movimientos-modal-button danger"
                onClick={ejecutarAnulacion}
              >
                Confirmar anulación
              </button>

            </div>

          </div>

        </div>
      )}



    </section>
  );
}
