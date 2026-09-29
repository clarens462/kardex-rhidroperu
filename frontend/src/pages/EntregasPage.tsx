import {
  esUnidadEntera,
  sanitizarCantidad,
} from "../utils/cantidades";

import {
  IconActualizar,
  IconAgregar,
  IconAnular,
  IconBuscar,
  IconCerrar,
  IconConfirmar,
  IconCantidad,
  IconCosto,
  IconProducto,
  IconEliminar,
  IconProyecto,
  IconSimular,
  IconStockArrow,
  IconStockDisponible,
  IconStockEvolucion,
} from "../ui/iconBank";

import {
  useEffect,
  useMemo,
  useState,
} from "react";

import type {
  FormEvent,
} from "react";

import {
  anularEntrega,
  buscarStockEntrega,
  registrarEntrega,
  simularEntrega,
} from "../api/entregas";

import {
  crearProyecto,
  listarProyectos,
} from "../api/proyectos";

import {
  ProyectosModal,
} from "../components/ProyectosModal";

import type {
  EntregaAnulacionRespuesta,
  EntregaCrear,
  EntregaRespuesta,
  EntregaStockItem,
} from "../types/entrega";

import type {
  Proyecto,
} from "../types/proyecto";
import "./EntregasPage.css";


interface LineaEntrega {
  producto: EntregaStockItem;
  cantidad: string;
}


function fechaHoy(): string {
  const ahora = new Date();

  const year = ahora.getFullYear();

  const month = String(
    ahora.getMonth() + 1,
  ).padStart(2, "0");

  const day = String(
    ahora.getDate(),
  ).padStart(2, "0");

  return `${year}-${month}-${day}`;
}


function formatearNumero(
  valor: string | number,
): string {
  const n = Number(valor);

  if (!Number.isFinite(n)) {
    return "0";
  }

  return new Intl.NumberFormat(
    "es-PE",
    {
      maximumFractionDigits: 2,
    },
  ).format(n);
}


function formatearDinero(
  valor: string | number,
): string {
  const n = Number(valor);

  if (!Number.isFinite(n)) {
    return "S/ 0.00";
  }

  return new Intl.NumberFormat(
    "es-PE",
    {
      style: "currency",
      currency: "PEN",
      minimumFractionDigits: 2,
    },
  ).format(n);
}


function obtenerError(
  error: unknown,
): string {
  if (
    typeof error === "object" &&
    error !== null &&
    "response" in error
  ) {
    const respuesta = (
      error as {
        response?: {
          data?: {
            detail?: unknown;
          };
        };
      }
    ).response;

    const detail =
      respuesta?.data?.detail;

    if (typeof detail === "string") {
      return detail;
    }

    if (Array.isArray(detail)) {
      return detail
        .map((item:any) => {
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

  return (
    "No se pudo completar la operación."
  );
}


export function EntregasPage() {
  const [fecha, setFecha] =
    useState(fechaHoy());

  const [
    proyectos,
    setProyectos,
  ] = useState<Proyecto[]>([]);

  const [
    proyectoId,
    setProyectoId,
  ] = useState("");

  const [
    busquedaProyecto,
    setBusquedaProyecto,
  ] = useState("");

  const [
    mostrarOpcionesProyecto,
    setMostrarOpcionesProyecto,
  ] = useState(false);

  const [
    mostrarProyectos,
    setMostrarProyectos,
  ] = useState(false);

  const [
    mostrarNuevoProyecto,
    setMostrarNuevoProyecto,
  ] = useState(false);

  const [
    nombreNuevoProyecto,
    setNombreNuevoProyecto,
  ] = useState("");

  const [
    guardandoProyecto,
    setGuardandoProyecto,
  ] = useState(false);

  const tipoDocumento = "GUIA_SALIDA";

  const [
    numeroDocumento,
    setNumeroDocumento,
  ] = useState("");

  const [
    observacion,
    setObservacion,
  ] = useState("");

  const [
    busqueda,
    setBusqueda,
  ] = useState("");

  const [
    productos,
    setProductos,
  ] = useState<EntregaStockItem[]>([]);

  const [
    lineas,
    setLineas,
  ] = useState<LineaEntrega[]>([]);

  const [
    simulacion,
    setSimulacion,
  ] = useState<EntregaRespuesta | null>(
    null,
  );

  const [
    entregaRegistrada,
    setEntregaRegistrada,
  ] = useState<EntregaRespuesta | null>(
    null,
  );


  const [
    entregaAnulada,
    setEntregaAnulada,
  ] = useState<EntregaAnulacionRespuesta | null>(
    null,
  );

  const [
    mostrarAnulacion,
    setMostrarAnulacion,
  ] = useState(false);

  const [
    motivoAnulacion,
    setMotivoAnulacion,
  ] = useState("");

  const [
    anulando,
    setAnulando,
  ] = useState(false);

  const [
    cargando,
    setCargando,
  ] = useState(false);

  const [
    buscando,
    setBuscando,
  ] = useState(false);

  const [
    procesando,
    setProcesando,
  ] = useState(false);

  const [
    error,
    setError,
  ] = useState<string | null>(
    null,
  );


  const invalidarSimulacion = () => {
    setSimulacion(null);
    setEntregaRegistrada(null);
    setEntregaAnulada(null);
    setMostrarAnulacion(false);
    setMotivoAnulacion("");
  };


  const cargarProyectos = async (
    seleccionarId?: number,
  ) => {
    const respuesta =
      await listarProyectos({
        soloActivos: true,
      });

    setProyectos(respuesta);

    if (
      seleccionarId &&
      respuesta.some(
        (item:any) =>
          item.id === seleccionarId,
      )
    ) {
      setProyectoId(
        String(seleccionarId),
      );

      return;
    }

    setProyectoId(
      (actual) => {
        if (
          actual &&
          respuesta.some(
            (item:any) =>
              String(item.id) === actual,
          )
        ) {
          return actual;
        }

        return "";
      },
    );
  };


  const cargarInicial = async () => {
    setCargando(true);
    setError(null);

    try {
      const [
        listaProyectos,
        stock,
      ] = await Promise.all([
        listarProyectos({
          soloActivos: true,
        }),
        buscarStockEntrega(),
      ]);

      setProyectos(
        listaProyectos,
      );

      setProductos(
        stock.items,
      );

    } catch (e) {
      setError(
        obtenerError(e),
      );

    } finally {
      setCargando(false);
    }
  };


  useEffect(() => {
    void cargarInicial();
  }, []);


  useEffect(() => {
    let cancelado = false;

    const temporizador =
      window.setTimeout(
        async () => {
          if (!cancelado) {
            setBuscando(true);
          }

          try {
            const respuesta =
              await buscarStockEntrega(
                busqueda.trim(),
              );

            if (!cancelado) {
              setProductos(
                respuesta.items,
              );
            }
          } catch (e) {
            if (!cancelado) {
              setError(
                obtenerError(e),
              );
            }
          } finally {
            if (!cancelado) {
              setBuscando(false);
            }
          }
        },
        250,
      );

    return () => {
      cancelado = true;

      window.clearTimeout(
        temporizador,
      );
    };
  }, [busqueda]);


  const agregarProducto = (
    producto: EntregaStockItem,
  ) => {
    const existe =
      lineas.some(
        (linea) =>
          linea.producto
            .producto_id ===
          producto.producto_id,
      );

    if (existe) {
      return;
    }

    setLineas(
      (actuales) => [
        ...actuales,
        {
          producto,
          cantidad: "1",
        },
      ],
    );

    setError(null);
    invalidarSimulacion();
  };


  const eliminarProducto = (
    productoId: number,
  ) => {
    setLineas(
      (actuales) =>
        actuales.filter(
          (linea) =>
            linea.producto
              .producto_id !==
            productoId,
        ),
    );

    invalidarSimulacion();
  };


  const cambiarCantidad = (
    productoId: number,
    cantidad: string,
  ) => {
    setLineas(
      (actuales) =>
        actuales.map(
          (linea) =>
            linea.producto
              .producto_id ===
            productoId
              ? {
                  ...linea,
                  cantidad,
                }
              : linea,
        ),
    );

    invalidarSimulacion();
  };


  const construirPayload =
    (): EntregaCrear | null => {
      setError(null);

      if (!fecha) {
        setError(
          "Selecciona la fecha.",
        );

        return null;
      }

      if (!proyectoId) {
        setError(
          "Selecciona un proyecto.",
        );

        return null;
      }

      if (
        !tipoDocumento.trim()
      ) {
        setError(
          "Selecciona el tipo de documento.",
        );

        return null;
      }

      if (
        !numeroDocumento.trim()
      ) {
        setError(
          "Ingresa el número de documento.",
        );

        return null;
      }

      if (lineas.length === 0) {
        setError(
          "Agrega al menos un material.",
        );

        return null;
      }

      const detalles:
        EntregaCrear["detalles"] = [];

      for (
        const linea of lineas
      ) {
        const cantidad =
          Number(linea.cantidad);

        const disponible =
          Number(
            linea.producto
              .disponible,
          );

        if (
          !Number.isFinite(cantidad) ||
          cantidad <= 0
        ) {
          setError(
            `Cantidad inválida para ${linea.producto.codigo}.`,
          );

          return null;
        }

        if (
          cantidad >
          disponible
        ) {
          setError(
            `Stock insuficiente para ${linea.producto.codigo}. ` +
            `Disponible: ${formatearNumero(disponible)}.`,
          );

          return null;
        }

        detalles.push({
          producto_id:
            linea.producto
              .producto_id,
          cantidad,
        });
      }

      return {
        fecha,
        proyecto_id:
          Number(proyectoId),
        tipo_documento:
          tipoDocumento.trim(),
        numero_documento:
          numeroDocumento.trim(),
        observacion:
          observacion.trim() ||
          null,
        detalles,
      };
    };


  const ejecutarSimulacion =
    async () => {
      const datos =
        construirPayload();

      if (!datos) {
        return;
      }

      setProcesando(true);

      try {
        const respuesta =
          await simularEntrega(
            datos,
          );

        setSimulacion(
          respuesta,
        );

        setEntregaRegistrada(
          null,
        );

      } catch (e) {
        setError(
          obtenerError(e),
        );

      } finally {
        setProcesando(false);
      }
    };


  const confirmarEntrega =
    async () => {
      const datos =
        construirPayload();

      if (!datos) {
        return;
      }

      if (!simulacion) {
        setError(
          "Primero debes simular la entrega.",
        );

        return;
      }

      const confirmar =
        window.confirm(
          "?Confirmas el registro definitivo de esta entrega?",
        );

      if (!confirmar) {
        return;
      }

      setProcesando(true);

      try {
        const respuesta =
          await registrarEntrega(
            datos,
          );
        // INVENTARIO_FISICO_PENDIENTE
        if (!("movimiento_id" in respuesta)) {
          window.alert(
            respuesta.mensaje
            + "\n\nInventario: "
            + respuesta.inventario_codigo,
          );

          nuevaEntrega();
          return;
        }

        setEntregaRegistrada(
          respuesta,
        );

        setEntregaAnulada(null);
        setMostrarAnulacion(false);
        setMotivoAnulacion("");

        setSimulacion(
          respuesta,
        );

        const stock =
          await buscarStockEntrega(
            busqueda,
          );

        setProductos(
          stock.items,
        );

      } catch (e) {
        setError(
          obtenerError(e),
        );

      } finally {
        setProcesando(false);
      }
    };


  const crearProyectoRapido =
    async (
      event: FormEvent,
    ) => {
      event.preventDefault();

      const nombre =
        nombreNuevoProyecto
          .trim()
          .replace(
            /\s+/g,
            " ",
          );

      if (nombre.length < 2) {
        setError(
          "Ingresa el nombre del proyecto.",
        );

        return;
      }

      setGuardandoProyecto(true);
      setError(null);

      try {
        const proyecto =
          await crearProyecto({
            nombre,
          });

        await cargarProyectos(
          proyecto.id,
        );

        setBusquedaProyecto(
          proyecto.nombre,
        );

        setMostrarOpcionesProyecto(
          false,
        );

        setNombreNuevoProyecto("");
        setMostrarNuevoProyecto(false);

        invalidarSimulacion();

      } catch (e) {
        setError(
          obtenerError(e),
        );

      } finally {
        setGuardandoProyecto(false);
      }
    };


  const confirmarAnulacionEntrega =
    async () => {
      if (
        !entregaRegistrada
        || anulando
      ) {
        return;
      }

      const motivo =
        motivoAnulacion.trim();

      if (motivo.length < 5) {
        setError(
          "Ingresa un motivo de anulación de al menos 5 caracteres.",
        );
        return;
      }

      const continuar =
        window.confirm(
          "Se anulará la entrega y se restaurará el stock y los lotes FIFO originales. ?Deseas continuar?",
        );

      if (!continuar) {
        return;
      }

      setAnulando(true);
      setError(null);

      try {
        const respuesta =
          await anularEntrega(
            entregaRegistrada.movimiento_id,
            {
              motivo,
            },
          );

        setEntregaAnulada(respuesta);
        setSimulacion(null);

        setMostrarAnulacion(false);
        setMotivoAnulacion("");

        const stock =
          await buscarStockEntrega(
            busqueda,
          );

        setProductos(stock.items);
      } catch (e) {
        setError(
          obtenerError(e),
        );
      } finally {
        setAnulando(false);
      }
    };


  const nuevaEntrega = () => {
    setFecha(fechaHoy());
    setProyectoId("");
    setBusquedaProyecto("");
    setMostrarOpcionesProyecto(false);
    setNumeroDocumento("");
    setObservacion("");
    setLineas([]);
    setSimulacion(null);
    setEntregaRegistrada(null);
    setEntregaAnulada(null);
    setMostrarAnulacion(false);
    setMotivoAnulacion("");
    setError(null);

    setBusqueda("");
  };


  const proyectoSeleccionado =
    useMemo(
      () =>
        proyectos.find(
          (proyecto) =>
            String(proyecto.id) ===
            proyectoId,
        ) ?? null,
      [
        proyectos,
        proyectoId,
      ],
    );


  const proyectosFiltrados =
    useMemo(
      () => {
        const texto =
          busquedaProyecto
            .trim()
            .toLocaleLowerCase(
              "es-PE",
            );

        const candidatos =
          !texto
            ? proyectos
            : proyectos.filter(
                (proyecto) =>
                  proyecto.nombre
                    .toLocaleLowerCase(
                      "es-PE",
                    )
                    .includes(texto),
              );

        return candidatos
          .sort(
            (a, b) => {
              if (!texto) {
                return a.nombre.localeCompare(
                  b.nombre,
                  "es",
                );
              }

              const aNombre =
                a.nombre
                  .toLocaleLowerCase(
                    "es-PE",
                  );

              const bNombre =
                b.nombre
                  .toLocaleLowerCase(
                    "es-PE",
                  );

              const aInicio =
                aNombre.startsWith(
                  texto,
                );

              const bInicio =
                bNombre.startsWith(
                  texto,
                );

              if (
                aInicio &&
                !bInicio
              ) {
                return -1;
              }

              if (
                !aInicio &&
                bInicio
              ) {
                return 1;
              }

              return a.nombre.localeCompare(
                b.nombre,
                "es",
              );
            },
          )
          .slice(0, 15);
      },
      [
        proyectos,
        busquedaProyecto,
      ],
    );


  const cantidadTotal =
    useMemo(
      () =>
        lineas.reduce(
          (total, linea) => {
            const n =
              Number(
                linea.cantidad,
              );

            return (
              total +
              (
                Number.isFinite(n)
                  ? n
                  : 0
              )
            );
          },
          0,
        ),
      [lineas],
    );


  return (
    <div className="entregas-page">
      <header className="entregas-heading">
        <div>
          <div className="entregas-eyebrow">
            ALMACÉN
          </div>

          <h1>
            Nueva entrega
          </h1>

          <p>
            Salida de materiales con
            valorización FIFO y
            trazabilidad por proyecto.
          </p>
        </div>

        <button
          type="button"
          className="entregas-refresh"
          disabled={cargando}
          onClick={() =>
            void cargarInicial()
          }
        >
          <IconActualizar size={17} />

          {cargando
            ? "Actualizando..."
            : "Actualizar"}
        </button>
      </header>

      {error && (
        <div className="entregas-error">
          {error}
        </div>
      )}

      {entregaRegistrada && !entregaAnulada && (
        <div className="entregas-success">
          <IconConfirmar size={18} />

          <div>
            <strong>
              Entrega registrada correctamente
            </strong>

            <span>
              Movimiento #
              {
                entregaRegistrada
                  .movimiento_id
              }
              {" ? "}
              {formatearDinero(
                entregaRegistrada
                  .costo_total,
              )}
            </span>
          </div>

          <div className="entregas-success-actions">
            <button
              type="button"
              className="entregas-annul-trigger"
              disabled={anulando}
              onClick={() => {
                setMostrarAnulacion(true);
                setError(null);
              }}
            >
              <IconAnular size={16} />

              Anular entrega
            </button>

            <button
              type="button"
              onClick={nuevaEntrega}
            >
              Nueva entrega
            </button>
          </div>
        </div>
      )}

      {entregaRegistrada
        && !entregaAnulada
        && mostrarAnulacion && (
          <div className="entregas-annul-panel">
            <div className="entregas-annul-heading">
              <IconAnular size={20} />

              <div>
                <strong>
                  Anular entrega
                </strong>

                <span>
                  El movimiento se conservar? en el historial y el stock se restaurar? automáticamente.
                </span>
              </div>
            </div>

            <label>
              <span>
                Motivo de anulación *
              </span>

              <textarea
                rows={3}
                maxLength={500}
                value={motivoAnulacion}
                placeholder="Ej.: Se digitó una cantidad incorrecta."
                disabled={anulando}
                onChange={(event) =>
                  setMotivoAnulacion(
                    event.target.value,
                  )
                }
              />
            </label>

            <div className="entregas-annul-actions">
              <button
                type="button"
                disabled={anulando}
                onClick={() => {
                  setMostrarAnulacion(false);
                  setMotivoAnulacion("");
                }}
              >
                Cancelar
              </button>

              <button
                type="button"
                className="danger"
                disabled={
                  anulando
                  || motivoAnulacion.trim().length < 5
                }
                onClick={() =>
                  void confirmarAnulacionEntrega()
                }
              >
                <IconAnular size={17} />

                {anulando
                  ? "Anulando..."
                  : "Confirmar anulación"}
              </button>
            </div>
          </div>
        )}

      {entregaAnulada && (
        <div className="entregas-annulled">
          <IconAnular size={20} />

          <div>
            <strong>
              Entrega anulada ? stock restaurado
            </strong>

            <span>
              Movimiento #
              {entregaAnulada.movimiento_id}
              {" ? "}
              Motivo: {entregaAnulada.motivo}
            </span>
          </div>

          <button
            type="button"
            onClick={nuevaEntrega}
          >
            Nueva entrega
          </button>
        </div>
      )}

      <section className="entregas-card">
        <div className="entregas-section-title">
          <div>
            <strong>
              Datos de la entrega
            </strong>

            <span>
              Proyecto y documento
              asociado a la salida.
            </span>
          </div>
        </div>

        <div className="entregas-form-grid">
          <label>
            <span>Fecha *</span>

            <input
              type="date"
              value={fecha}
              onChange={(event) => {
                setFecha(
                  event.target.value,
                );

                invalidarSimulacion();
              }}
            />
          </label>

          <div className="entregas-project-field">
            <div className="entregas-label-row">
              <span>Proyecto *</span>

              <div className="entregas-project-actions">
                <button
                  type="button"
                  className="project-new"
                  onClick={() =>
                    setMostrarNuevoProyecto(
                      (actual) =>
                        !actual,
                    )
                  }
                >
                  <IconAgregar size={15} />
                  Nuevo proyecto
                </button>

                <button
                  type="button"
                  className="project-manage"
                  onClick={() =>
                    setMostrarProyectos(
                      true,
                    )
                  }
                >
                  <IconProyecto size={15} />
                  Administrar
                </button>
              </div>
            </div>

            <div className="entregas-project-search">
              <IconBuscar size={17} />

              <input
                type="text"
                value={busquedaProyecto}
                placeholder="Buscar proyecto por nombre"
                autoComplete="off"
                onFocus={(event) => {
                  if (
                    proyectoSeleccionado &&
                    !busquedaProyecto
                  ) {
                    setBusquedaProyecto(
                      proyectoSeleccionado.nombre,
                    );
                  }

                  setMostrarOpcionesProyecto(
                    true,
                  );

                  event.currentTarget.select();
                }}
                onChange={(event) => {
                  setBusquedaProyecto(
                    event.target.value,
                  );

                  setProyectoId("");

                  setMostrarOpcionesProyecto(
                    true,
                  );

                  invalidarSimulacion();
                }}
                onBlur={() => {
                  window.setTimeout(
                    () =>
                      setMostrarOpcionesProyecto(
                        false,
                      ),
                    120,
                  );
                }}
              />

              {(
                busquedaProyecto ||
                proyectoId
              ) && (
                <button
                  type="button"
                  className="entregas-project-clear"
                  aria-label="Limpiar proyecto"
                  onMouseDown={(event) =>
                    event.preventDefault()
                  }
                  onClick={() => {
                    setBusquedaProyecto("");
                    setProyectoId("");
                    setMostrarOpcionesProyecto(
                      true,
                    );
                    invalidarSimulacion();
                  }}
                >
                  <IconCerrar size={16} />
                </button>
              )}

              {mostrarOpcionesProyecto && (
                <div className="entregas-project-options">
                  {proyectosFiltrados.length ===
                  0 ? (
                    <div className="entregas-project-empty">
                      No se encontraron proyectos activos.
                    </div>
                  ) : (
                    proyectosFiltrados.map(
                      (proyecto) => (
                        <button
                          type="button"
                          key={proyecto.id}
                          className={
                            String(
                              proyecto.id,
                            ) ===
                            proyectoId
                              ? "selected"
                              : ""
                          }
                          onMouseDown={(
                            event,
                          ) =>
                            event.preventDefault()
                          }
                          onClick={() => {
                            setProyectoId(
                              String(
                                proyecto.id,
                              ),
                            );

                            setBusquedaProyecto(
                              proyecto.nombre,
                            );

                            setMostrarOpcionesProyecto(
                              false,
                            );

                            invalidarSimulacion();
                          }}
                        >
                          <span>
                            {proyecto.nombre}
                          </span>

                          <small>
                            ID {proyecto.id}
                          </small>
                        </button>
                      ),
                    )
                  )}
                </div>
              )}
            </div>

            {mostrarNuevoProyecto && (
              <form
                className="entregas-project-create"
                onSubmit={
                  crearProyectoRapido
                }
              >
                <input
                  autoFocus
                  type="text"
                  maxLength={200}
                  value={
                    nombreNuevoProyecto
                  }
                  placeholder={
                    "Nombre del nuevo proyecto"
                  }
                  onChange={(event) =>
                    setNombreNuevoProyecto(
                      event.target.value,
                    )
                  }
                />

                <button
                  type="submit"
                  disabled={
                    guardandoProyecto
                  }
                >
                  {guardandoProyecto
                    ? "Guardando..."
                    : "Crear"}
                </button>
              </form>
            )}
          </div>


          <label>
            <span>
              Tipo de documento
            </span>

            <div className="entregas-fixed-field">
              Guía de salida
            </div>
          </label>

          <label>
            <span>
              Número de documento *
            </span>

            <input
              type="text"
              maxLength={60}
              value={numeroDocumento}
              placeholder="Ej. GS-0001"
              onChange={(event) => {
                setNumeroDocumento(
                  event.target.value,
                );

                invalidarSimulacion();
              }}
            />
          </label>

          <label className="entregas-full">
            <span>
              Observación
            </span>

            <textarea
              value={observacion}
              placeholder={
                "Detalle opcional de la salida"
              }
              onChange={(event) => {
                setObservacion(
                  event.target.value,
                );

                invalidarSimulacion();
              }}
            />
          </label>
        </div>
      </section>

      <section className="entregas-card">
        <div className="entregas-section-title">
          <div>
            <strong>
              Buscar materiales
            </strong>

            <span>
              Solo materiales con stock
              disponible en ALM-001.
            </span>
          </div>
        </div>

        <div className="entregas-search">
          <IconBuscar size={18} />

          <input
            type="search"
            value={busqueda}
            onChange={(event) =>
              setBusqueda(
                event.target.value,
              )
            }
            placeholder={
              "Buscar por código, descripción o marca"
            }
          />

          {buscando && (
            <span className="entregas-search-status">
              Buscando...
            </span>
          )}
        </div>

        <div className="entregas-product-list">
          {productos.length === 0 ? (
            <div className="entregas-empty">
              No se encontraron materiales
              disponibles.
            </div>
          ) : (
            productos.map(
              (producto) => {
                const agregado =
                  lineas.some(
                    (linea) =>
                      linea.producto
                        .producto_id ===
                      producto.producto_id,
                  );

                return (
                  <button
                    type="button"
                    key={
                      producto.producto_id
                    }
                    className={
                      "entregas-product " +
                      (
                        agregado
                          ? "selected"
                          : ""
                      )
                    }
                    disabled={agregado}
                    onClick={() =>
                      agregarProducto(
                        producto,
                      )
                    }
                  >
                    <div>
                      <strong>
                        {producto.codigo}
                      </strong>

                      <span>
                        {
                          producto
                            .descripcion
                        }
                      </span>

                      <small>
                        {producto.marca ||
                          "Sin marca"}
                        {" · "}
                        {producto.unidad}
                      </small>
                    </div>

                    <div className="entregas-product-stock">
                      <div className="entregas-product-stock-icon">
                        <IconStockDisponible size={20} />
                      </div>

                      <div className="entregas-product-stock-body">
                        <small>
                          Stock disponible
                        </small>

                        <strong>
                          {formatearNumero(
                            producto.disponible,
                          )}
                          <span className="entregas-line-stock-unit">
                            {producto.unidad}
                          </span>
                        </strong>
                      </div>
                    </div>
                  </button>
                );
              },
            )
          )}
        </div>
      </section>

      <section className="entregas-card">
        <div className="entregas-section-title">
          <div>
            <strong>
              Materiales a entregar
            </strong>

            <span>
              {lineas.length}
              {" producto(s) · "}
              {formatearNumero(
                cantidadTotal,
              )}
              {" unidades"}
            </span>
          </div>
        </div>

        {lineas.length === 0 ? (
          <div className="entregas-empty">
            Aún no has agregado
            materiales.
          </div>
        ) : (
          <div className="entregas-lines">
            <div className="entregas-lines-head">
              <span>Material</span>
              <span>Disponible</span>
              <span>Cantidad</span>
              <span />
            </div>

            {lineas.map(
              (linea) => (
                <div
                  className="entregas-line"
                  key={
                    linea.producto
                      .producto_id
                  }
                >
                  <div>
                    <strong>
                      {
                        linea.producto
                          .codigo
                      }
                    </strong>

                    <span>
                      {
                        linea.producto
                          .descripcion
                      }
                    </span>

                    <small>
                      {
                        linea.producto
                          .unidad
                      }
                    </small>
                  </div>

                  <div className="entregas-line-stock-card">
                    <div className="entregas-line-stock-icon">
                      <IconStockDisponible size={20} />
                    </div>

                    <div className="entregas-line-stock-body">
                      <span className="entregas-line-stock-label">
                        Stock disponible:
                      </span>

                      <div className="entregas-line-stock-value">
                        <span>
                          {formatearNumero(
                            linea.producto
                              .disponible,
                          )}
                        </span>

                        <span className="entregas-line-stock-unit">
                          {linea.producto.unidad}
                        </span>
                      </div>
                    </div>
                  </div>

                  <input
                    type="text"
                    inputMode={
                      esUnidadEntera(
                        linea.producto.unidad,
                      )
                        ? "numeric"
                        : "decimal"
                    }
                    max={
                      linea.producto
                        .disponible
                    }
                    value={linea.cantidad}
                    onChange={(event) =>
                      cambiarCantidad(
                        linea.producto
                          .producto_id,
                        sanitizarCantidad(
                      event.target.value,
                      linea.producto.unidad,
                    ),
                      )
                    }
                  />

                  <button
                    type="button"
                    aria-label="Eliminar"
                    onClick={() =>
                      eliminarProducto(
                        linea.producto
                          .producto_id,
                      )
                    }
                  >
                    <IconEliminar size={16} />
                  </button>
                </div>
              ),
            )}
          </div>
        )}

        <div className="entregas-actions">
          <button
            type="button"
            className="secondary"
            disabled={
              procesando ||
              lineas.length === 0
            }
            onClick={() =>
              void ejecutarSimulacion()
            }
          >
            <IconSimular size={17} />

            {procesando
              ? "Procesando..."
              : "Simular FIFO"}
          </button>

          <button
            type="button"
            className="primary"
            disabled={
              procesando ||
              !simulacion ||
              entregaRegistrada !== null
            }
            onClick={() =>
              void confirmarEntrega()
            }
          >
            <IconConfirmar size={17} />

            Registrar entrega
          </button>
        </div>
      </section>

      {simulacion && (
        <section className="entregas-card entregas-simulation">
          <div className="entregas-section-title">
            <div>
              <strong>
                {entregaRegistrada
                  ? "Entrega confirmada"
                  : "Simulación FIFO"}
              </strong>

              <span>
                Valorización real de
                los lotes consumidos.
              </span>
            </div>
          </div>

          <div className="entregas-sim-summary">
            <div className="entregas-summary-card">
              <div className="entregas-summary-icon product">
                <IconProducto size={20} />
              </div>

              <div className="entregas-summary-content">
                <span>Productos</span>

                <strong>
                {
                  simulacion
                    .total_productos
                }
              </strong>
              </div>
            </div>

            <div className="entregas-summary-card">
              <div className="entregas-summary-icon quantity">
                <IconCantidad size={20} />
              </div>

              <div className="entregas-summary-content">
                <span>Cantidad</span>

                <strong>
                {formatearNumero(
                  simulacion
                    .cantidad_total,
                )}
              </strong>
              </div>
            </div>

            <div className="entregas-summary-card">
              <div className="entregas-summary-icon cost">
                <IconCosto size={20} />
              </div>

              <div className="entregas-summary-content">
                <span>Costo FIFO</span>

                <strong>
                {formatearDinero(
                  simulacion
                    .costo_total,
                )}
              </strong>
              </div>
            </div>
          </div>

          <div className="entregas-fifo">
            {simulacion.detalles.map(
              (detalle) => (
                <article
                  key={
                    detalle.producto_id
                  }
                >
                  <header>
                    <div>
                      <strong>
                        {detalle.codigo}
                      </strong>

                      <span>
                        {
                          detalle
                            .descripcion
                        }
                      </span>
                    </div>

                    <strong>
                      {formatearDinero(
                        detalle
                          .costo_total,
                      )}
                    </strong>
                  </header>

                  <div className="entregas-stock-after-card">
                    <div className="entregas-stock-after-card-icon">
                      <IconStockDisponible size={20} />
                    </div>

                    <div>
                      <small>
                        Stock después de la entrega
                      </small>

                      <strong>
                        <span>
                          {formatearNumero(
                            detalle.stock_nuevo,
                          )}
                        </span>

                        <span>
                          {detalle.unidad}
                        </span>
                      </strong>
                    </div>
                  </div>

                  <div className="entregas-stock-evolution">
                    <div className="entregas-stock-evolution-title">
                      <IconStockEvolucion size={18} />
                      <span>Evolución de stock</span>
                    </div>

                    <div className="entregas-stock-step entregas-stock-step-before">
                      <small>Antes</small>
                      <strong>
                        {formatearNumero(
                          detalle.stock_anterior,
                        )}
                      </strong>
                    </div>

                    <div className="entregas-stock-arrow">
                      <IconStockArrow size={18} />
                    </div>

                    <div className="entregas-stock-step entregas-stock-step-out">
                      <small>Salida</small>
                      <strong>
                        {formatearNumero(
                          detalle.cantidad,
                        )}
                      </strong>
                    </div>

                    <div className="entregas-stock-arrow">
                      <IconStockArrow size={18} />
                    </div>

                    <div className="entregas-stock-step entregas-stock-step-after">
                      <small>Después</small>
                      <strong>
                        {formatearNumero(
                          detalle.stock_nuevo,
                        )}
                      </strong>
                    </div>
                  </div>

                  <div className="entregas-fifo-lots">
                    {detalle.fifo.map(
                      (fifo) => (
                        <div
                          key={fifo.lote_id}
                        >
                          <span>
                            Lote #
                            {fifo.lote_id}
                          </span>

                          <span>
                            {
                              fifo
                                .fecha_entrada
                            }
                          </span>

                          <span>
                            {formatearNumero(
                              fifo
                                .cantidad_consumida,
                            )}
                          </span>

                          <span>
                            {formatearDinero(
                              fifo
                                .costo_unitario_real,
                            )}
                            /u
                          </span>

                          <strong>
                            {formatearDinero(
                              fifo
                                .costo_total_real,
                            )}
                          </strong>
                        </div>
                      ),
                    )}
                  </div>
                </article>
              ),
            )}
          </div>
        </section>
      )}

      <ProyectosModal
        abierto={mostrarProyectos}
        onCerrar={() =>
          setMostrarProyectos(false)
        }
        onCambio={(proyecto) => {
          const activo =
            proyecto?.estado
              .trim()
              .toUpperCase() ===
            "ACTIVO";

          void cargarProyectos(
            activo
              ? proyecto.id
              : undefined,
          );

          invalidarSimulacion();
        }}
      />
    </div>
  );
}
