import {
  IconActualizar,
  IconAlmacen,
  IconAnterior,
  IconBuscar,
  IconSiguiente,
  IconStockBuscar,
} from "../ui/iconBank";
import {
  useCallback,
  useEffect,
  useState,
  useRef,
} from "react";

import {
  actualizarStockMinimo,
  obtenerAlmacenesStock,
  obtenerStock,
} from "../api/stock";
import type {
  AlmacenStock,
  StockListado,
} from "../types/stock";

import "./StockPage.css";
import { descargarCsv, leerTodasLasPaginas } from "../utils/exportarCsv";
import { useAuth } from "../auth/AuthContext";
import { mensajeApi } from "../api/client";
import { ErpState } from "../components/erp/ErpFeedback";


const LIMITE = 25;


function formatearCantidad(
  valor: string | number,
): string {
  const numero = Number(valor);

  if (!Number.isFinite(numero)) {
    return String(valor);
  }

  return new Intl.NumberFormat(
    "es-PE",
    {
      maximumFractionDigits: 2,
    },
  ).format(numero);
}


function formatearMoneda(
  valor: string | number,
): string {
  const numero = Number(valor);

  if (!Number.isFinite(numero)) {
    return "S/ 0.00";
  }

  return new Intl.NumberFormat(
    "es-PE",
    {
      style: "currency",
      currency: "PEN",
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    },
  ).format(numero);
}


export function StockPage() {
  const { usuario } = useAuth();
  const puedeEditarMinimo = usuario?.rol === 'ADMIN' || usuario?.rol === 'ALMACEN';
  const requestSequence = useRef(0);
  const [errorMinimo, setErrorMinimo] = useState<string | null>(null);
  const [stock, setStock] =
    useState<StockListado | null>(null);

  const [almacenes, setAlmacenes] =
    useState<AlmacenStock[]>([]);

  const [buscarInput, setBuscarInput] =
    useState("");

  const [buscar, setBuscar] =
    useState("");

  const [almacen, setAlmacen] =
    useState(() => new URLSearchParams(window.location.search).get('almacen') ?? '');

  const [
    soloDisponibles,
    setSoloDisponibles,
  ] = useState(false);

  const [
    soloBajoMinimo,
    setSoloBajoMinimo,
  ] = useState(false);

  const [pagina, setPagina] =
    useState(1);

  const [cargando, setCargando] =
    useState(true);

  const [error, setError] =
    useState<string | null>(null);

  const [editandoMinimo, setEditandoMinimo] =
    useState<number | null>(null);

  const [minimoInput, setMinimoInput] =
    useState("");

  const [guardandoMinimo, setGuardandoMinimo] =
    useState(false);


  const [exportando, setExportando] = useState(false);
  const [exportacion, setExportacion] = useState<{ ok: boolean; texto: string } | null>(null);

  // Export every page for the active filters; values exactly as returned by the stock API.
  async function exportarStock() {
    if (exportando) return;
    setExportando(true);
    setExportacion(null);
    try {
      const items = await leerTodasLasPaginas((p, limite) => obtenerStock({ incluir_sin_stock: true, buscar: buscar || undefined, almacen: almacen || undefined, solo_disponibles: soloDisponibles, solo_bajo_minimo: soloBajoMinimo, pagina: p, limite }));
      descargarCsv(`stock-${new Date().toISOString().slice(0, 10)}.csv`, [
        ["Almacén", "Código", "Descripción", "Marca", "Unidad", "Cantidad", "Reservado", "Disponible", "Costo promedio", "Valor stock", "Stock mínimo", "Estado"],
        ...items.map(i => [i.almacen_codigo, i.codigo, i.descripcion, i.marca, i.unidad, i.cantidad, i.reservado, i.disponible, i.costo_promedio_actual, i.valor_stock, i.stock_minimo, i.estado_stock]),
      ]);
      setExportacion({ ok: true, texto: `Exportación generada: ${items.length.toLocaleString("es-PE")} registros.` });
    } catch (failure) {
      setExportacion({ ok: false, texto: mensajeApi(failure, "No se pudo generar la exportación.") });
    } finally {
      setExportando(false);
    }
  }

  const cargarStock = useCallback(
    async () => {
      const sequence = ++requestSequence.current;
      setCargando(true);
      setError(null);

      try {
        const resultado =
          await obtenerStock({
            incluir_sin_stock: true,
            buscar:
              buscar || undefined,
            almacen:
              almacen || undefined,
            solo_disponibles:
              soloDisponibles,
            solo_bajo_minimo:
              soloBajoMinimo,
            pagina,
            limite: LIMITE,
          });

        if (sequence === requestSequence.current) setStock(resultado);
      } catch (failure) {
        if (sequence === requestSequence.current) setError(mensajeApi(failure, "No se pudo cargar el stock. Verifica la conexión y reintenta."));
      } finally {
        if (sequence === requestSequence.current) setCargando(false);
      }
    },
    [
      buscar,
      almacen,
      soloDisponibles,
      soloBajoMinimo,
      pagina,
    ],
  );


  useEffect(() => {
    obtenerAlmacenesStock()
      .then(setAlmacenes)
      .catch((failure) => {
        setError(
          mensajeApi(failure, "No se pudieron cargar los almacenes."),
        );
      });
  }, []);


  useEffect(() => {
    void cargarStock();
  }, [cargarStock]);


  useEffect(() => {
    const temporizador =
      window.setTimeout(
        () => {
          setPagina(1);
          setBuscar(
            buscarInput.trim(),
          );
        },
        250,
      );

    return () => {
      window.clearTimeout(
        temporizador,
      );
    };
  }, [buscarInput]);


  const cambiarAlmacen = (
    codigo: string,
  ) => {
    setPagina(1);
    setAlmacen(codigo);
  };


  const cambiarDisponibles = (
    valor: boolean,
  ) => {
    setPagina(1);
    setSoloDisponibles(valor);
  };


  const abrirEdicionMinimo = (
    stockId: number,
    valor: string,
  ) => {
    if (!puedeEditarMinimo) return;
    setErrorMinimo(null);
    setEditandoMinimo(stockId);

    const numero = Number(valor);

    setMinimoInput(
      Number.isFinite(numero)
        ? String(numero)
        : "",
    );
  };


  const cancelarEdicionMinimo = () => {
    setErrorMinimo(null);
    setEditandoMinimo(null);
    setMinimoInput("");
  };


  const guardarStockMinimo = async (
    stockId: number,
  ) => {
    if (guardandoMinimo || !puedeEditarMinimo) return;
    const valor = Number(
      minimoInput.replace(",", "."),
    );

    if (
      minimoInput.trim() === "" ||
      !Number.isFinite(valor) ||
      valor < 0
    ) {
      setErrorMinimo("Ingresa un stock mínimo mayor o igual a cero.");
      return;
    }

    setGuardandoMinimo(true);
    setErrorMinimo(null);

    try {
      await actualizarStockMinimo(
        stockId,
        valor,
      );

      setEditandoMinimo(null);
      setMinimoInput("");

      await cargarStock();
    } catch (failure) {
      setErrorMinimo(mensajeApi(failure, "No se pudo guardar el mínimo. Conservamos tu valor para reintentar."));
    } finally {
      setGuardandoMinimo(false);
    }
  };


  const limpiarFiltros = () => {
    setBuscarInput("");
    setBuscar("");
    setAlmacen("");
    setSoloDisponibles(false);
    setSoloBajoMinimo(false);
    setPagina(1);
  };


  return (
    <div className="stock-page">
      <div className="stock-heading">
        <div>
          <div className="stock-eyebrow">
            ALMACÉN
          </div>

          <h1>Stock actual</h1>

          <p>
            Consulta existencias por producto
            y almacén en tiempo real.
          </p>
        </div>

        <div className="stock-header-actions">
        <button
          className="stock-refresh"
          type="button"
          onClick={() => void exportarStock()}
          disabled={cargando || exportando || !stock?.total}
        >
          {exportando ? "Exportando…" : "Exportar CSV (Excel)"}
        </button>
        <button
          className="stock-refresh"
          type="button"
          onClick={() =>
            void cargarStock()
          }
          disabled={cargando}
        >
          <IconActualizar
            size={17}
            className={
              cargando
                ? "stock-spin"
                : ""
            }
          />
          Actualizar
        </button>
        </div>
      </div>
      {exportacion && <p className="stock-export-status" role={exportacion.ok ? "status" : "alert"}>{exportacion.texto}</p>}

      <section className="stock-summary">
        <article className="stock-summary-card is-value">
          <div className="stock-summary-icon">
            <IconStockBuscar size={21} />
          </div>

          <div>
            <span>Valor inventario</span>
            <strong>
              {stock
                ? formatearMoneda(
                    stock.valor_inventario,
                  )
                : "—"}
            </strong>
            <small>
              Valorizado por lotes actuales
            </small>
          </div>
        </article>

        <article className="stock-summary-card">
          <div className="stock-summary-icon">
            <IconStockBuscar size={21} />
          </div>

          <div>
            <span>Registros</span>
            <strong>
              {stock?.total ?? "—"}
            </strong>
            <small>
              Productos por almacén
            </small>
          </div>
        </article>

        <article className="stock-summary-card is-available">
          <div className="stock-summary-icon">
            <IconAlmacen size={21} />
          </div>

          <div>
            <span>Productos con stock</span>
            <strong>
              {stock?.registros_con_disponibilidad ??
                "—"}
            </strong>
            <small>
              Existencia actual mayor a cero
            </small>
          </div>
        </article>

        <article className="stock-summary-card is-empty">
          <div className="stock-summary-icon">
            <IconAlmacen size={21} />
          </div>

          <div>
            <span>Productos agotados</span>
            <strong>
              {stock?.registros_sin_disponibilidad ??
                "—"}
            </strong>
            <small>
              Sin existencia actual
            </small>
          </div>
        </article>

        <article className="stock-summary-card is-warning">
          <div className="stock-summary-icon">
            <IconStockBuscar size={21} />
          </div>

          <div>
            <span>Bajo mínimo</span>
            <strong>
              {stock?.productos_bajo_minimo ??
                "—"}
            </strong>
            <small>
              Requieren revisión de reposición
            </small>
          </div>
        </article>

        <article className="stock-summary-card">
          <div className="stock-summary-icon">
            <IconStockBuscar size={21} />
          </div>

          <div>
            <span>Unidades en inventario</span>
            <strong>
              {stock
                ? formatearCantidad(
                    stock.cantidad_total,
                  )
                : "—"}
            </strong>
            <small>
              Existencia física total
            </small>
          </div>
        </article>

        <article className="stock-summary-card">
          <div className="stock-summary-icon">
            <IconAlmacen size={21} />
          </div>

          <div>
            <span>Almacén</span>
            <strong>
              {almacen || "Todos"}
            </strong>
            <small>
              Alcance del filtro actual
            </small>
          </div>
        </article>
      </section>

      <section className="stock-panel">
        <div className="stock-filters">
          <div className="stock-search">
            <IconBuscar size={18} />

            <input
              type="search"
              aria-label="Buscar productos"
              value={buscarInput}
              onChange={(event) =>
                setBuscarInput(
                  event.target.value,
                )
              }
              placeholder={
                "Buscar por código, " +
                "descripción o marca"
              }
            />

          </div>

          <select
            value={almacen}
            onChange={(event) =>
              cambiarAlmacen(
                event.target.value,
              )
            }
            aria-label="Filtrar por almacén"
          >
            <option value="">
              Todos los almacenes
            </option>

            {almacenes.map((item) => (
              <option
                key={item.id}
                value={item.codigo}
              >
                {item.codigo} — {item.nombre}
              </option>
            ))}
          </select>

          <label className="stock-check">
            <input
              type="checkbox"
              checked={soloDisponibles}
              onChange={(event) =>
                cambiarDisponibles(
                  event.target.checked,
                )
              }
            />
            Solo con stock
          </label>

          <label className="stock-check stock-check-warning">
            <input
              type="checkbox"
              checked={soloBajoMinimo}
              onChange={(event) => {
                setSoloBajoMinimo(
                  event.target.checked,
                );
                setPagina(1);
              }}
            />

            <span>
              Requiere reposición
            </span>
          </label>

          <button
            type="button"
            className="stock-clear"
            onClick={limpiarFiltros}
          >
            Limpiar
          </button>
        </div>

        {error && (
          <ErpState kind="error" title="No se pudo actualizar el stock" description={error} onRetry={() => void cargarStock()} />
        )}

        <div className="stock-valuation-note">
          <strong>
            Valorización actual:
          </strong>
          {" "}
          el costo promedio se calcula con
          los lotes que conservan saldo y el
          valor de stock corresponde a la
          existencia física actual.
        </div>

        <div className="stock-table-wrap" role="region" aria-label="Existencias por producto y almacén" tabIndex={0} aria-busy={cargando}>
          <table className="stock-table">
            <caption className="stock-table-caption">Existencias físicas · {stock?.total ?? '—'} registros{cargando ? ' · Actualizando…' : ''}</caption>
            <thead>
              <tr>
                <th scope="col">Almacén</th>
                <th scope="col">Código</th>
                <th scope="col">Descripción</th>
                <th scope="col">Marca</th>
                <th scope="col">Unidad</th>

                <th scope="col" className="stock-number">
                  Cantidad
                </th>

                <th scope="col" className="stock-number">
                  Cantidad actual
                </th>

                <th scope="col" className="stock-number">
                  Stock mínimo
                </th>

                <th scope="col">
                  Estado
                </th>

                <th scope="col" className="stock-number">
                  Reposición
                </th>

                <th scope="col" className="stock-number">
                  Costo promedio
                </th>

                <th scope="col" className="stock-number">
                  Valor stock
                </th>
              </tr>
            </thead>

            <tbody>
              {cargando ? (
                <tr>
                  <td
                    colSpan={11}
                    className="stock-empty"
                  >
                    Cargando stock...
                  </td>
                </tr>
              ) : stock?.items.length ? (
                stock.items.map((item) => (
                  <tr key={`${item.almacen_id}-${item.producto_id}`}>
                    <td>
                      <span className="stock-warehouse">
                        {item.almacen_codigo}
                      </span>
                    </td>

                    <td className="stock-code">
                      {item.codigo}
                    </td>

                    <td>
                      <div className="stock-description">
                        {item.descripcion}
                      </div>
                    </td>

                    <td>
                      {item.marca || "—"}
                    </td>

                    <td>
                      {item.unidad}
                    </td>

                    <td className="stock-number">
                      {formatearCantidad(
                        item.cantidad,
                      )}
                    </td>

                    <td
                      className={
                        "stock-number " +
                        "stock-available"
                      }
                    >
                      {formatearCantidad(
                        item.cantidad,
                      )}
                    </td>

                    <td className="stock-number">
                      {puedeEditarMinimo && item.stock_id !== null && editandoMinimo ===
                      item.stock_id ? (
                        <div className="stock-minimum-editor">
                          <input
                            type="number"
                            min="0"
                            step="0.01"
                            aria-invalid={!!errorMinimo}
                            aria-describedby={errorMinimo ? `minimo-error-${item.stock_id}` : undefined}
                            disabled={guardandoMinimo}
                            value={minimoInput}
                            autoFocus
                            onFocus={(event) =>
                              event.currentTarget.select()
                            }
                            onChange={(event) =>
                              setMinimoInput(
                                event.target.value,
                              )
                            }
                            aria-label={
                              `Stock mínimo de ${item.codigo}`
                            }
                          />

                          <button
                            type="button"
                            disabled={guardandoMinimo}
                            onClick={() =>
                              void guardarStockMinimo(
                                item.stock_id!,
                              )
                            }
                          >
                            Guardar
                          </button>

                          <button
                            type="button"
                            className="is-cancel"
                            disabled={guardandoMinimo}
                            onClick={
                              cancelarEdicionMinimo
                            }
                          >
                            Cancelar
                          </button>
                          {errorMinimo && <small className="erp-field-error" role="alert" id={`minimo-error-${item.stock_id}`}>{errorMinimo}</small>}
                        </div>
                      ) : puedeEditarMinimo && item.stock_id !== null ? (
                        <button
                          type="button"
                          className="stock-minimum-button"
                          onClick={() =>
                            abrirEdicionMinimo(
                              item.stock_id!,
                              item.stock_minimo,
                            )
                          }
                        >
                          {formatearCantidad(
                            item.stock_minimo,
                          )}
                        </button>
                      ) : <span>{formatearCantidad(item.stock_minimo)}</span>}
                    </td>

                    <td>
                      <span
                        className={
                          "stock-status " +
                          (
                            item.estado_stock ===
                            "AGOTADO"
                              ? "is-empty"
                              : item.estado_stock ===
                                  "BAJO_MINIMO"
                                ? "is-warning"
                                : "is-ok"
                          )
                        }
                      >
                        {item.estado_stock ===
                        "AGOTADO"
                          ? "Agotado"
                          : item.estado_stock ===
                              "BAJO_MINIMO"
                            ? "Bajo mínimo"
                            : "OK"}
                      </span>

                      {Number(
                        item.faltante_minimo,
                      ) > 0 && (
                        <small className="stock-shortage">
                          Faltan{" "}
                          {formatearCantidad(
                            item.faltante_minimo,
                          )}{" "}
                          para el mínimo
                        </small>
                      )}
                    </td>

                    <td className="stock-number">
                      {Number(
                        item.faltante_minimo,
                      ) > 0 ? (
                        <span className="stock-replenishment">
                          Reponer{" "}
                          {formatearCantidad(
                            item.faltante_minimo,
                          )}
                        </span>
                      ) : (
                        <span className="stock-replenishment is-none">
                          —
                        </span>
                      )}
                    </td>

                    <td className="stock-number stock-cost">
                      {formatearMoneda(
                        item.costo_promedio_actual,
                      )}
                    </td>

                    <td className="stock-number stock-value">
                      {formatearMoneda(
                        item.valor_stock,
                      )}
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td
                    colSpan={11}
                    className="stock-empty"
                  >
                    No se encontraron productos
                    con los filtros seleccionados.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="stock-pagination">
          <span>
            {stock
              ? (
                  `Página ${stock.pagina} de ${
                    stock.total_paginas || 1
                  } · ${stock.total} registros`
                )
              : "—"}
          </span>

          <div>
            <button
              type="button"
              disabled={
                cargando ||
                pagina <= 1
              }
              onClick={() =>
                setPagina(
                  (actual) =>
                    Math.max(
                      1,
                      actual - 1,
                    ),
                )
              }
            >
              <IconAnterior size={17} />
              Anterior
            </button>

            <button
              type="button"
              disabled={
                cargando ||
                !stock ||
                pagina >=
                  stock.total_paginas
              }
              onClick={() =>
                setPagina(
                  (actual) =>
                    actual + 1,
                )
              }
            >
              Siguiente
              <IconSiguiente size={17} />
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}
