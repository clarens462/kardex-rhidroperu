import {
  BarChart3,
  CalendarDays,
  FilterX,
  PackageMinus,
  RefreshCw,
  RotateCcw,
  ShoppingCart,
  TrendingUp,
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
import { descargarCsv } from '../utils/exportarCsv';
import { mensajeApi } from '../api/client';
import { ErpDataTable } from '../components/erp/ErpDataTable';
import { ErpPageHeader, ErpState } from '../components/erp/ErpFeedback';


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
  const [errorCatalogos,setErrorCatalogos]=useState('');
  const [catalogoVersion,setCatalogoVersion]=useState(0);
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
    version,
    setVersion,
  ] = useState(0);


  useEffect(() => {
    let activo = true;

    void obtenerCatalogosReporte()
      .then((respuesta) => {
        if (activo) {
          setCatalogos(respuesta);
          setErrorCatalogos('');
        }
      })
      .catch(error => {
        if (activo) {
          setErrorCatalogos(
            mensajeApi(error,'No se pudieron cargar los catálogos del reporte.'),
          );
        }
      });

    return () => {
      activo = false;
    };
  }, [catalogoVersion]);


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

        if(!signal?.aborted)setReporte(respuesta);
      } catch (error) {
        if (signal?.aborted) {
          return;
        }

        setError(
          mensajeApi(error,'No se pudo generar el reporte ejecutivo.'),
        );
      } finally {
        if (!signal?.aborted) {
          setCargando(false);
        }
      }
    },
    [
      filtros,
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
  }, [cargar,version]);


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

    setFiltros({
      ...formulario,
    });
  }


  function limpiar() {
    const nuevos = {
      ...filtrosIniciales,
    };


    setFormulario(nuevos);
    setFiltros(nuevos);
  }


  const variacion =
    reporte?.kpis
      .variacion_consumo_pct;

  function exportarTendencia(){
    if(!reporte||cargando||error)return;
    descargarCsv(`tendencia-inventario-${reporte.periodo.fecha_desde}-${reporte.periodo.fecha_hasta}.csv`,[['Desde','Hasta','Periodo','Compras','Entregas','Devoluciones','Apertura','Ajustes'],...reporte.tendencia.map(item=>[reporte.periodo.fecha_desde,reporte.periodo.fecha_hasta,item.periodo,item.compras,item.entregas,item.devoluciones,item.apertura,item.ajustes])]);
  }
  // Full report as one Excel-compatible CSV: every value comes from the confirmed server response.
  function exportarReporte(){
    if(!reporte||cargando||error)return;
    const k=reporte.kpis,p=reporte.periodo;
    descargarCsv(`reporte-inventario-${p.fecha_desde}-${p.fecha_hasta}.csv`,[
      ['Reporte de inventario y consumo','Desde',p.fecha_desde,'Hasta',p.fecha_hasta],[],
      ['Indicador','Valor (S/)'],['Movimientos',k.total_movimientos],['Valor movido',k.valor_movido],['Compras',k.compras_valor],['Entregas',k.entregas_valor],['Devoluciones',k.devoluciones_valor],['Apertura',k.apertura_valor],['Ajustes positivos',k.ajustes_positivos_valor],['Ajustes negativos',k.ajustes_negativos_valor],['Consumo neto',k.consumo_neto],[],
      ['Distribución por tipo','Movimientos','Valor (S/)'],...reporte.distribucion.map(i=>[i.tipo,i.movimientos,i.valor]),[],
      ['Consumo por proyecto','Valor (S/)'],...reporte.top_proyectos.map(i=>[i.nombre,i.valor_consumo]),[],
      ['Producto','Descripción','Unidad','Cantidad neta','Valor consumo (S/)'],...reporte.top_productos.map(i=>[i.codigo,i.descripcion,i.unidad,i.cantidad_neta,i.valor_consumo]),[],
      ['Proveedor','Compras','Valor compras (S/)'],...reporte.top_proveedores.map(i=>[i.razon_social,i.compras,i.valor_compras]),[],
      ['Periodo','Compras','Entregas','Devoluciones','Apertura','Ajustes'],...reporte.tendencia.map(i=>[i.periodo,i.compras,i.entregas,i.devoluciones,i.apertura,i.ajustes]),
    ]);
  }


  return (
    <section className="reportes-page">
      <ErpPageHeader title="Inventario y consumo" description="Compras, entregas, devoluciones y consumo valorizado según el periodo confirmado por el servidor." actions={<><button type="button" className="erp-button" disabled={cargando} onClick={()=>setVersion(v=>v+1)}>Actualizar reporte</button><button type="button" className="erp-button" disabled={!reporte||cargando||!!error} onClick={exportarTendencia}>Exportar tendencia CSV</button><button type="button" className="erp-button" disabled={!reporte||cargando||!!error} onClick={exportarReporte} title="Archivo CSV con todo el reporte; se abre en Excel.">Exportar reporte CSV (Excel)</button><button type="button" className="erp-button" disabled={!reporte||cargando||!!error} onClick={()=>window.print()} title="Abre el diálogo de impresión del navegador; elige «Guardar como PDF» para obtener el archivo. No es un PDF generado por el servidor.">Imprimir o guardar PDF (navegador)</button></>}/>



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

        <label><span>Proyecto</span><select aria-label="Proyecto del reporte" value={formulario.proyecto_id||''} onChange={event=>cambiarFiltro('proyecto_id',event.target.value)} disabled={!catalogos||!!errorCatalogos}><option value="">Todos los proyectos</option>{catalogos?.proyectos.map(item=><option key={item.id} value={item.id}>{item.nombre} - {item.estado}</option>)}</select></label>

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


      {errorCatalogos&&<ErpState kind="error" title="Catálogos del reporte no disponibles" description={errorCatalogos} onRetry={()=>setCatalogoVersion(v=>v+1)}/>}
      {cargando&&reporte&&<ErpState kind="loading" title="Actualizando reporte…" description="Los datos visibles pertenecen al último periodo confirmado. La exportación se habilitará al terminar."/>}
      {error&&reporte&&<p role="status">Se conservan los datos del último periodo confirmado, indicado a continuación. Corrige los filtros o actualiza antes de exportar.</p>}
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


          <details className="erp-card reportes-datos"><summary>Ver datos de la tendencia y distribución</summary>
            <p>Valores del servidor para el periodo confirmado. La tabla permite consultar el gráfico con teclado o lector de pantalla.</p>
            <ErpDataTable rows={reporte.tendencia} rowKey={item=>item.periodo} caption="Tendencia mensual del reporte" columns={[
              {key:'periodo',label:'Periodo',render:item=>item.periodo},
              {key:'compras',label:'Compras',render:item=>moneda(item.compras)},
              {key:'entregas',label:'Entregas',render:item=>moneda(item.entregas)},
              {key:'devoluciones',label:'Devoluciones',render:item=>moneda(item.devoluciones)},
              {key:'apertura',label:'Apertura',render:item=>moneda(item.apertura)},
              {key:'ajustes',label:'Ajustes',render:item=>moneda(item.ajustes)},
            ]}/>
            <ErpDataTable rows={reporte.distribucion} rowKey={item=>item.tipo} caption="Distribución por tipo de movimiento" columns={[
              {key:'tipo',label:'Tipo',render:item=>item.tipo},
              {key:'movimientos',label:'Movimientos',render:item=>item.movimientos},
              {key:'valor',label:'Valor',render:item=>moneda(item.valor)},
            ]}/>
          </details>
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
