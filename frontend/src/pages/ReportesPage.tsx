import {
  BarChart3,
  CalendarDays,
  FilterX,
  PackageMinus,
  RefreshCw,
  RotateCcw,
  Search,
  ShoppingCart,
  TrendingUp,
  X,
} from "lucide-react";
import {
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";
import type { FormEvent } from "react";

import {
  obtenerCatalogosReporte,
  obtenerReporteInventario,
} from "../api/reportes";
import type {
  ReporteCatalogos,
  ReporteFiltros,
  ReporteInventario,
} from "../types/reporte";

import "./ReportesPage.css";


function normalizarBusqueda(
  valor: string,
): string {
  return valor
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLocaleLowerCase("es-PE");
}


function fechaLocal(): string {
  const hoy = new Date();

  return [
    hoy.getFullYear(),
    String(
      hoy.getMonth() + 1,
    ).padStart(2, "0"),
    String(
      hoy.getDate(),
    ).padStart(2, "0"),
  ].join("-");
}


function inicioMesLocal(): string {
  const hoy = new Date();

  return [
    hoy.getFullYear(),
    String(
      hoy.getMonth() + 1,
    ).padStart(2, "0"),
    "01",
  ].join("-");
}


function numero(
  valor: number | string,
): number {
  const resultado = Number(valor);

  return Number.isFinite(resultado)
    ? resultado
    : 0;
}


function moneda(
  valor: number | string,
): string {
  return new Intl.NumberFormat(
    "es-PE",
    {
      style: "currency",
      currency: "PEN",
      minimumFractionDigits: 2,
    },
  ).format(numero(valor));
}


function formatoNumero(
  valor: number | string,
): string {
  return new Intl.NumberFormat(
    "es-PE",
    {
      maximumFractionDigits: 2,
    },
  ).format(numero(valor));
}




function esMesParcial(
  periodo: string,
  fechaDesde: string,
  fechaHasta: string,
): boolean {
  const [
    yearText,
    monthText,
  ] = periodo.split("-");

  const year = Number(yearText);
  const month = Number(monthText);

  const primerDiaMes =
    `${yearText}-${monthText}-01`;

  const ultimoDia =
    new Date(
      year,
      month,
      0,
    ).getDate();

  const ultimoDiaMes =
    `${yearText}-${monthText}-${String(
      ultimoDia,
    ).padStart(2, "0")}`;

  return (
    fechaDesde > primerDiaMes ||
    fechaHasta < ultimoDiaMes
  );
}


function monedaCompacta(
  valor: number,
): string {
  return new Intl.NumberFormat(
    "es-PE",
    {
      style: "currency",
      currency: "PEN",
      notation: "compact",
      maximumFractionDigits: 1,
    },
  ).format(valor);
}


function etiquetaMes(
  periodo: string,
): string {
  const [
    year,
    month,
  ] = periodo.split("-");

  const fecha = new Date(
    Number(year),
    Number(month) - 1,
    1,
  );

  return new Intl.DateTimeFormat(
    "es-PE",
    {
      month: "short",
      year: "2-digit",
    },
  ).format(fecha);
}


const filtrosIniciales:
  ReporteFiltros = {
    fecha_desde: inicioMesLocal(),
    fecha_hasta: fechaLocal(),
  };


export function ReportesPage() {
  const [
    reporte,
    setReporte,
  ] = useState<ReporteInventario | null>(
    null,
  );

  const [
    catalogos,
    setCatalogos,
  ] = useState<ReporteCatalogos | null>(
    null,
  );

  const [
    formulario,
    setFormulario,
  ] = useState<ReporteFiltros>(
    filtrosIniciales,
  );

  const [
    filtros,
    setFiltros,
  ] = useState<ReporteFiltros>(
    filtrosIniciales,
  );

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
    busquedaProyecto,
    setBusquedaProyecto,
  ] = useState("");

  const [
    mostrarProyectos,
    setMostrarProyectos,
  ] = useState(false);

  const [
    errorProyecto,
    setErrorProyecto,
  ] = useState<string | null>(
    null,
  );


  const [
    version,
    setVersion,
  ] = useState(0);


  useEffect(() => {
    let activo = true;

    void obtenerCatalogosReporte()
      .then((respuesta) => {
        if (activo) {
          setCatalogos(respuesta);
        }
      })
      .catch(() => {
        if (activo) {
          setError(
            "No se pudieron cargar los catálogos del reporte.",
          );
        }
      });

    return () => {
      activo = false;
    };
  }, []);


  const cargar = useCallback(
    async (
      signal?: AbortSignal,
    ) => {
      setCargando(true);
      setError(null);

      try {
        const respuesta =
          await obtenerReporteInventario(
            filtros,
            signal,
          );

        setReporte(respuesta);
      } catch {
        if (signal?.aborted) {
          return;
        }

        setError(
          "No se pudo generar el reporte ejecutivo.",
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
    const controller =
      new AbortController();

    void cargar(
      controller.signal,
    );

    return () => {
      controller.abort();
    };
  }, [cargar]);


  const proyectosFiltrados =
    useMemo(() => {
      const proyectos =
        catalogos?.proyectos || [];

      const termino =
        normalizarBusqueda(
          busquedaProyecto.trim(),
        );

      const resultado =
        termino
          ? proyectos.filter(
              (proyecto) =>
                normalizarBusqueda(
                  proyecto.nombre,
                ).includes(termino),
            )
          : proyectos;

      return resultado.slice(0, 12);
    }, [
      catalogos,
      busquedaProyecto,
    ]);


  const consumoChart =
    useMemo(() => {
      if (!reporte) {
        return {
          maximo: 1,
          puntos: [],
        };
      }

      const base =
        reporte.tendencia.map(
          (item) => {
            const valor = Math.max(
              0,
              numero(item.entregas) -
                numero(
                  item.devoluciones,
                ),
            );

            return {
              periodo: item.periodo,
              valor,
              parcial:
                esMesParcial(
                  item.periodo,
                  reporte.periodo
                    .fecha_desde,
                  reporte.periodo
                    .fecha_hasta,
                ),
            };
          },
        );

      const maximo = Math.max(
        1,
        ...base.map(
          (item) => item.valor,
        ),
      );

      const izquierda = 86;
      const derecha = 956;
      const arriba = 28;
      const abajo = 222;
      const recorridoX =
        derecha - izquierda;
      const recorridoY =
        abajo - arriba;

      const puntos = base.map(
        (item, index) => {
          const x =
            base.length <= 1
              ? (
                  izquierda +
                  recorridoX / 2
                )
              : (
                  izquierda +
                  (
                    recorridoX *
                    index
                  ) /
                    (
                      base.length -
                      1
                    )
                );

          const y =
            abajo -
            (
              item.valor /
              maximo
            ) *
              recorridoY;

          return {
            ...item,
            x,
            y,
          };
        },
      );

      return {
        maximo,
        puntos,
      };
    }, [reporte]);


  const indicadoresAbastecimiento =
    useMemo(() => {
      if (!reporte) {
        return {
          cobertura: null as
            number | null,
          tasaDevolucion: null as
            number | null,
          brecha: 0,
        };
      }

      const compras = numero(
        reporte.kpis.compras_valor,
      );

      const consumo = numero(
        reporte.kpis.consumo_neto,
      );

      const entregas = numero(
        reporte.kpis.entregas_valor,
      );

      const devoluciones = numero(
        reporte.kpis
          .devoluciones_valor,
      );

      return {
        cobertura:
          consumo > 0
            ? (
                compras /
                consumo *
                100
              )
            : null,

        tasaDevolucion:
          entregas > 0
            ? (
                devoluciones /
                entregas *
                100
              )
            : null,

        brecha:
          compras - consumo,
      };
    }, [reporte]);


  const maxProyecto =
    useMemo(() => {
      if (!reporte) {
        return 1;
      }

      return Math.max(
        1,
        ...reporte.top_proyectos.map(
          (item) =>
            numero(item.valor_consumo),
        ),
      );
    }, [reporte]);


  const maxProducto =
    useMemo(() => {
      if (!reporte) {
        return 1;
      }

      return Math.max(
        1,
        ...reporte.top_productos.map(
          (item) =>
            numero(item.valor_consumo),
        ),
      );
    }, [reporte]);


  function cambiarFiltro(
    campo: keyof ReporteFiltros,
    valor: string,
  ) {
    setFormulario(
      (actual) => ({
        ...actual,
        [campo]:
          campo.endsWith("_id")
            ? (
                valor
                  ? Number(valor)
                  : undefined
              )
            : valor,
      }),
    );
  }


  function aplicar(
    event: FormEvent,
  ) {
    event.preventDefault();

    if (
      formulario.fecha_desde &&
      formulario.fecha_hasta &&
      formulario.fecha_desde >
        formulario.fecha_hasta
    ) {
      setError(
        "La fecha desde no puede ser posterior a la fecha hasta.",
      );
      return;
    }

    if (
      busquedaProyecto.trim() &&
      !formulario.proyecto_id
    ) {
      setErrorProyecto(
        "Selecciona un proyecto válido de la lista.",
      );

      setMostrarProyectos(true);
      return;
    }

    setErrorProyecto(null);

    setFiltros({
      ...formulario,
    });
  }


  function limpiar() {
    const nuevos = {
      ...filtrosIniciales,
    };

    setBusquedaProyecto("");
    setMostrarProyectos(false);
    setErrorProyecto(null);

    setFormulario(nuevos);
    setFiltros(nuevos);
  }


  const variacion =
    reporte?.kpis
      .variacion_consumo_pct;


  return (
    <section className="reportes-page">
      <header className="reportes-header">
        <div>
          <div className="reportes-kicker">
            <BarChart3 size={18} />
            Reporte ejecutivo
          </div>

          <h1>
            Inventario y consumo
          </h1>

          <p>
            Lectura gerencial de compras,
            entregas, devoluciones y consumo
            valorizado.
          </p>
        </div>

        <button
          type="button"
          className="reportes-refresh"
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
                ? "reportes-spin"
                : undefined
            }
          />

          Actualizar
        </button>
      </header>


      <form
        className="reportes-filters"
        onSubmit={aplicar}
      >
        <label>
          <span>
            <CalendarDays size={15} />
            Desde
          </span>

          <input
            type="date"
            value={
              formulario.fecha_desde ||
              ""
            }
            onChange={(event) =>
              cambiarFiltro(
                "fecha_desde",
                event.target.value,
              )
            }
          />
        </label>

        <label>
          <span>
            Hasta
          </span>

          <input
            type="date"
            value={
              formulario.fecha_hasta ||
              ""
            }
            onChange={(event) =>
              cambiarFiltro(
                "fecha_hasta",
                event.target.value,
              )
            }
          />
        </label>

        <div className="reportes-project-filter">
          <span className="reportes-filter-label">
            Proyecto
          </span>

          <div
            className={
              errorProyecto
                ? "reportes-project-input has-error"
                : "reportes-project-input"
            }
          >
            <Search size={16} />

            <input
              type="text"
              value={busquedaProyecto}
              placeholder="Todos los proyectos"
              autoComplete="off"
              onFocus={() =>
                setMostrarProyectos(
                  true,
                )
              }
              onBlur={() => {
                window.setTimeout(
                  () =>
                    setMostrarProyectos(
                      false,
                    ),
                  150,
                );
              }}
              onChange={(event) => {
                setBusquedaProyecto(
                  event.target.value,
                );

                setFormulario(
                  (actual) => ({
                    ...actual,
                    proyecto_id:
                      undefined,
                  }),
                );

                setErrorProyecto(null);
                setMostrarProyectos(
                  true,
                );
              }}
            />

            {busquedaProyecto && (
              <button
                type="button"
                className="reportes-project-clear"
                aria-label="Quitar proyecto"
                onMouseDown={(event) =>
                  event.preventDefault()
                }
                onClick={() => {
                  setBusquedaProyecto("");

                  setFormulario(
                    (actual) => ({
                      ...actual,
                      proyecto_id:
                        undefined,
                    }),
                  );

                  setErrorProyecto(null);
                  setMostrarProyectos(
                    true,
                  );
                }}
              >
                <X size={14} />
              </button>
            )}
          </div>

          {mostrarProyectos && (
            <div className="reportes-project-options">
              {proyectosFiltrados.length === 0 ? (
                <div className="reportes-project-message">
                  No existe un proyecto con ese nombre.
                </div>
              ) : (
                proyectosFiltrados.map(
                  (proyecto) => (
                    <button
                      type="button"
                      key={proyecto.id}
                      onMouseDown={(event) =>
                        event.preventDefault()
                      }
                      onClick={() => {
                        setBusquedaProyecto(
                          proyecto.nombre,
                        );

                        setFormulario(
                          (actual) => ({
                            ...actual,
                            proyecto_id:
                              proyecto.id,
                          }),
                        );

                        setErrorProyecto(null);
                        setMostrarProyectos(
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
            <small className="reportes-project-error">
              {errorProyecto}
            </small>
          )}
        </div>

        <label>
          <span>
            Proveedor
          </span>

          <select
            value={
              formulario.proveedor_id ||
              ""
            }
            onChange={(event) =>
              cambiarFiltro(
                "proveedor_id",
                event.target.value,
              )
            }
          >
            <option value="">
              Todos los proveedores
            </option>

            {catalogos?.proveedores.map(
              (item) => (
                <option
                  key={item.id}
                  value={item.id}
                >
                  {item.nombre}
                  {" - "}
                  {item.estado}
                </option>
              ),
            )}
          </select>
        </label>

        <label>
          <span>
            Almacén
          </span>

          <select
            value={
              formulario.almacen_id ||
              ""
            }
            onChange={(event) =>
              cambiarFiltro(
                "almacen_id",
                event.target.value,
              )
            }
          >
            <option value="">
              Todos los almacenes
            </option>

            {catalogos?.almacenes.map(
              (item) => (
                <option
                  key={item.id}
                  value={item.id}
                >
                  {item.codigo}
                  {" - "}
                  {item.nombre}
                </option>
              ),
            )}
          </select>
        </label>

        <div className="reportes-filter-actions">
          <button
            type="submit"
            className="primary"
          >
            Aplicar
          </button>

          <button
            type="button"
            className="secondary"
            onClick={limpiar}
          >
            <FilterX size={15} />
            Limpiar
          </button>
        </div>
      </form>


      {error && (
        <div
          className="reportes-alert"
          role="alert"
        >
          {error}
        </div>
      )}


      {cargando && !reporte ? (
        <div className="reportes-loading">
          <RefreshCw
            size={24}
            className="reportes-spin"
          />

          Generando reporte...
        </div>
      ) : reporte ? (
        <>
          <div className="reportes-period">
            Periodo analizado:{" "}
            <strong>
              {reporte.periodo.fecha_desde}
            </strong>
            {" a "}
            <strong>
              {reporte.periodo.fecha_hasta}
            </strong>
          </div>


          <section className="reportes-kpis">
            <article>
              <div className="reportes-kpi-icon">
                <ShoppingCart size={19} />
              </div>

              <span>
                Compras
              </span>

              <strong>
                {moneda(
                  reporte.kpis
                    .compras_valor,
                )}
              </strong>

              <small>
                Valor ingresado en el periodo
              </small>
            </article>

            <article>
              <div className="reportes-kpi-icon">
                <PackageMinus size={19} />
              </div>

              <span>
                Consumo neto
              </span>

              <strong>
                {moneda(
                  reporte.kpis
                    .consumo_neto,
                )}
              </strong>

              <small>
                Entregas menos devoluciones
              </small>
            </article>

            <article>
              <div className="reportes-kpi-icon">
                <RotateCcw size={19} />
              </div>

              <span>
                Devoluciones
              </span>

              <strong>
                {moneda(
                  reporte.kpis
                    .devoluciones_valor,
                )}
              </strong>

              <small>
                Retorno valorizado a stock
              </small>
            </article>

            <article>
              <div className="reportes-kpi-icon">
                <BarChart3 size={19} />
              </div>

              <span>
                Stock inicial
              </span>

              <strong>
                {moneda(
                  reporte.kpis
                    .apertura_valor,
                )}
              </strong>

              <small>
                Apertura separada de la operación
              </small>
            </article>

            <article>
              <div className="reportes-kpi-icon">
                <TrendingUp size={19} />
              </div>

              <span>
                Variación consumo
              </span>

              <strong>
                {variacion == null
                  ? "Sin base"
                  : `${
                      variacion >= 0
                        ? "+"
                        : ""
                    }${variacion.toFixed(1)}%`}
              </strong>

              <small>
                Frente al periodo anterior
              </small>
            </article>

            <article>
              <div className="reportes-kpi-icon">
                <BarChart3 size={19} />
              </div>

              <span>
                Movimientos
              </span>

              <strong>
                {
                  reporte.kpis
                    .total_movimientos
                }
              </strong>

              <small>
                Operaciones confirmadas
              </small>
            </article>
          </section>


          <section className="reportes-grid reportes-grid-main">
            <article className="reportes-card reportes-consumo-card">
              <div className="reportes-card-heading">
                <div>
                  <h2>
                    Evolución del consumo valorizado
                  </h2>

                  <p>
                    Consumo neto mensual:
                    entregas y EPP histórico
                    menos devoluciones.
                  </p>
                </div>
              </div>

              {consumoChart.puntos.length ? (
                <div className="reportes-consumo-chart">
                  <svg
                    viewBox="0 0 1000 280"
                    role="img"
                    aria-label="Evolución mensual del consumo valorizado"
                  >
                    {[0, 0.25, 0.5, 0.75, 1].map(
                      (fraccion) => {
                        const y =
                          222 -
                          fraccion * 194;

                        const valor =
                          consumoChart.maximo *
                          fraccion;

                        return (
                          <g key={fraccion}>
                            <line
                              x1="86"
                              x2="956"
                              y1={y}
                              y2={y}
                              className="reportes-consumo-grid-line"
                            />

                            <text
                              x="76"
                              y={y + 4}
                              textAnchor="end"
                              className="reportes-consumo-axis-label"
                            >
                              {monedaCompacta(
                                valor,
                              )}
                            </text>
                          </g>
                        );
                      },
                    )}

                    {consumoChart.puntos.length > 1 && (
                      <polyline
                        points={
                          consumoChart.puntos
                            .map(
                              (item) =>
                                `${item.x},${item.y}`,
                            )
                            .join(" ")
                        }
                        className="reportes-consumo-line"
                      />
                    )}

                    {consumoChart.puntos.map(
                      (item) => (
                        <g key={item.periodo}>
                          <circle
                            cx={item.x}
                            cy={item.y}
                            r="6"
                            className="reportes-consumo-point"
                          >
                            <title>
                              {`${etiquetaMes(
                                item.periodo,
                              )}: ${moneda(
                                item.valor,
                              )}`}
                            </title>
                          </circle>

                          <text
                            x={item.x}
                            y="252"
                            textAnchor="middle"
                            className="reportes-consumo-month-label"
                          >
                            {etiquetaMes(
                              item.periodo,
                            )}
                          </text>

                          {item.parcial && (
                            <text
                              x={item.x}
                              y="268"
                              textAnchor="middle"
                              className="reportes-consumo-partial-label"
                            >
                              parcial
                            </text>
                          )}
                        </g>
                      ),
                    )}
                  </svg>

                  <div className="reportes-consumo-values">
                    {consumoChart.puntos.map(
                      (item) => (
                        <div key={item.periodo}>
                          <span>
                            {etiquetaMes(
                              item.periodo,
                            )}
                            {item.parcial
                              ? " · parcial"
                              : ""}
                          </span>

                          <strong>
                            {moneda(
                              item.valor,
                            )}
                          </strong>
                        </div>
                      ),
                    )}
                  </div>
                </div>
              ) : (
                <p className="reportes-empty">
                  No hay consumo para el
                  periodo seleccionado.
                </p>
              )}

              <p className="reportes-chart-note">
                El gráfico conserva el valor
                mensual real. Los meses
                incompletos se identifican como
                parciales y no se extrapolan.
              </p>
            </article>


            <article className="reportes-card reportes-supply-card">
              <div className="reportes-card-heading">
                <div>
                  <h2>
                    Indicadores de abastecimiento
                  </h2>

                  <p>
                    Relación entre compras,
                    consumo y retornos.
                  </p>
                </div>
              </div>

              <div className="reportes-supply-metrics">
                <div>
                  <span>
                    Compras del periodo
                  </span>

                  <strong>
                    {moneda(
                      reporte.kpis
                        .compras_valor,
                    )}
                  </strong>
                </div>

                <div>
                  <span>
                    Consumo neto
                  </span>

                  <strong>
                    {moneda(
                      reporte.kpis
                        .consumo_neto,
                    )}
                  </strong>
                </div>

                <div>
                  <span>
                    Cobertura por compras
                  </span>

                  <strong>
                    {
                      indicadoresAbastecimiento
                        .cobertura == null
                        ? "Sin base"
                        : `${
                            indicadoresAbastecimiento
                              .cobertura
                              .toFixed(1)
                          }%`
                    }
                  </strong>

                  <small>
                    Compras / consumo neto
                  </small>
                </div>

                <div>
                  <span>
                    Tasa de devolución
                  </span>

                  <strong>
                    {
                      indicadoresAbastecimiento
                        .tasaDevolucion == null
                        ? "Sin base"
                        : `${
                            indicadoresAbastecimiento
                              .tasaDevolucion
                              .toFixed(1)
                          }%`
                    }
                  </strong>

                  <small>
                    Devoluciones / entregas
                  </small>
                </div>

                <div>
                  <span>
                    Brecha compras - consumo
                  </span>

                  <strong
                    className={
                      indicadoresAbastecimiento
                        .brecha < 0
                        ? "is-negative"
                        : "is-positive"
                    }
                  >
                    {moneda(
                      indicadoresAbastecimiento
                        .brecha,
                    )}
                  </strong>
                </div>

                <div>
                  <span>
                    Stock inicial
                  </span>

                  <strong>
                    {moneda(
                      reporte.kpis
                        .apertura_valor,
                    )}
                  </strong>
                </div>
              </div>

              <div className="reportes-supply-reading">
                {indicadoresAbastecimiento
                  .cobertura == null ? (
                  <p>
                    No existe consumo neto
                    suficiente para calcular
                    cobertura en este periodo.
                  </p>
                ) : indicadoresAbastecimiento
                    .cobertura >= 100 ? (
                  <p>
                    Las compras del periodo
                    cubren el consumo neto
                    registrado.
                  </p>
                ) : (
                  <p>
                    El consumo supera las
                    compras del periodo; parte
                    de la demanda se atiende
                    con existencias previas.
                  </p>
                )}
              </div>
            </article>
          </section>


          <section className="reportes-grid reportes-grid-ranking">
            <article className="reportes-card">
              <div className="reportes-card-heading">
                <div>
                  <h2>
                    Proyectos con mayor consumo
                  </h2>

                  <p>
                    Consumo neto valorizado.
                  </p>
                </div>
              </div>

              <div className="reportes-ranking">
                {reporte.top_proyectos.length ? (
                  reporte.top_proyectos.map(
                    (item, index) => (
                      <div
                        className="reportes-ranking-item"
                        key={item.proyecto_id}
                      >
                        <div>
                          <strong>
                            {index + 1}.{" "}
                            {item.nombre}
                          </strong>
                        </div>

                        <b>
                          {moneda(
                            item.valor_consumo,
                          )}
                        </b>

                        <div className="reportes-progress">
                          <i
                            style={{
                              width: `${
                                numero(
                                  item.valor_consumo,
                                ) /
                                maxProyecto *
                                100
                              }%`,
                            }}
                          />
                        </div>
                      </div>
                    ),
                  )
                ) : (
                  <p className="reportes-empty">
                    Sin consumo por proyecto.
                  </p>
                )}
              </div>
            </article>


            <article className="reportes-card">
              <div className="reportes-card-heading">
                <div>
                  <h2>
                    Productos de mayor impacto
                  </h2>

                  <p>
                    Ranking económico de consumo.
                  </p>
                </div>
              </div>

              <div className="reportes-ranking">
                {reporte.top_productos.length ? (
                  reporte.top_productos.map(
                    (item, index) => (
                      <div
                        className="reportes-ranking-item"
                        key={item.producto_id}
                      >
                        <div>
                          <strong>
                            {index + 1}.{" "}
                            {item.codigo}
                          </strong>

                          <span
                            title={
                              item.descripcion
                            }
                          >
                            {item.descripcion}
                          </span>
                        </div>

                        <b>
                          {moneda(
                            item.valor_consumo,
                          )}
                        </b>

                        <small>
                          {formatoNumero(
                            item.cantidad_neta,
                          )}
                          {" "}
                          {item.unidad}
                        </small>

                        <div className="reportes-progress">
                          <i
                            style={{
                              width: `${
                                numero(
                                  item.valor_consumo,
                                ) /
                                maxProducto *
                                100
                              }%`,
                            }}
                          />
                        </div>
                      </div>
                    ),
                  )
                ) : (
                  <p className="reportes-empty">
                    Sin consumo de productos.
                  </p>
                )}
              </div>
            </article>


            <article className="reportes-card">
              <div className="reportes-card-heading">
                <div>
                  <h2>
                    Principales proveedores
                  </h2>

                  <p>
                    Concentración del valor comprado.
                  </p>
                </div>
              </div>

              <div className="reportes-ranking">
                {reporte.top_proveedores.length ? (
                  reporte.top_proveedores.map(
                    (item, index) => (
                      <div
                        className="reportes-ranking-item"
                        key={item.proveedor_id}
                      >
                        <div>
                          <strong>
                            {index + 1}.{" "}
                            {item.razon_social}
                          </strong>

                          <span>
                            {item.compras}
                            {" compras"}
                          </span>
                        </div>

                        <b>
                          {moneda(
                            item.valor_compras,
                          )}
                        </b>
                      </div>
                    ),
                  )
                ) : (
                  <p className="reportes-empty">
                    Sin compras a proveedores.
                  </p>
                )}
              </div>
            </article>
          </section>


          <section className="reportes-insights">
            <div className="reportes-card-heading">
              <div>
                <h2>
                  Lectura ejecutiva
                </h2>

                <p>
                  Hallazgos calculados a partir
                  del periodo seleccionado.
                </p>
              </div>
            </div>

            <div className="reportes-insight-list">
              {reporte.hallazgos.map(
                (hallazgo, index) => (
                  <div
                    key={`${index}-${hallazgo}`}
                  >
                    <span>
                      {index + 1}
                    </span>

                    <p>
                      {hallazgo}
                    </p>
                  </div>
                ),
              )}
            </div>
          </section>
        </>
      ) : null}
    </section>
  );
}
