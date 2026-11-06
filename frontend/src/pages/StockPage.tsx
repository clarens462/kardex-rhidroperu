import {
  IconActualizar,
  IconBuscar,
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
import { ErpDataTable, ErpPagination } from "../components/erp/ErpDataTable";
import { descargarCsv, leerTodasLasPaginas } from "../utils/exportarCsv";
import { useAuth } from "../auth/AuthContext";
import { mensajeApi } from "../api/client";
import { ErpState, ErpStatusBadge } from "../components/erp/ErpFeedback";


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
  const [filtersOpen, setFiltersOpen] = useState(false);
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
      descargarCsv(`stockv2-${new Date().toISOString().slice(0, 10)}.csv`, [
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


  const pagination = stock && <ErpPagination page={stock.pagina} pages={stock.total_paginas} total={stock.total} disabled={cargando} onChange={value => {
    setPagina(value); if (window.matchMedia('(max-width:768px)').matches) document.getElementById('stock-resultados')?.scrollIntoView({ block: 'start' });
  }} />;
  return (
    <div className="stockv2-page erp-page">
      <div className="stockv2-heading">
        <div>
          <div className="stockv2-eyebrow">
            ALMACÉN
          </div>

          <h1>Stock actual</h1>

          <p>
            Consulta existencias por producto
            y almacén en tiempo real.
          </p>
        </div>

        <div className="stockv2-header-actions">
        <button
          className="erp-button"
          type="button"
          onClick={() => void exportarStock()}
          disabled={cargando || exportando || !stock?.total}
        >
          {exportando ? "Exportando…" : "Exportar CSV (Excel)"}
        </button>
        <button
          className="erp-button"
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
                ? "stockv2-spin"
                : ""
            }
          />
          Actualizar
        </button>
        </div>
      </div>
      {exportacion && <p className="stockv2-export-status" role={exportacion.ok ? "status" : "alert"}>{exportacion.texto}</p>}

      <dl className="stockv2-summary" aria-label="Resumen de existencias">
        <div><dt>Valor de inventario</dt><dd>{formatearMoneda(stock?.valor_inventario ?? 0)}</dd></div>
        <div><dt>Con stock</dt><dd>{stock?.registros_con_disponibilidad ?? '—'}</dd></div>
        <div><dt>Sin stock</dt><dd>{stock?.registros_sin_disponibilidad ?? '—'}</dd></div>
        <div><dt>Requieren reposición</dt><dd>{stock?.productos_bajo_minimo ?? '—'}</dd></div>
      </dl>

      <section className="stockv2-panel">
        <button type="button" className="erp-button erp-mobile-filter-toggle" aria-expanded={filtersOpen} aria-controls="stock-filtros" onClick={() => setFiltersOpen(!filtersOpen)}>Filtros y búsqueda · {[buscar, almacen, soloDisponibles, soloBajoMinimo].filter(Boolean).length} activos</button>
        <div id="stock-filtros" className="stockv2-filters erp-responsive-filters" data-open={filtersOpen}>
          <div className="stockv2-search">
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

          <label className="stockv2-check">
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

          <label className="stockv2-check stockv2-check-warning">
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
            className="erp-button"
            onClick={limpiarFiltros}
          >
            Limpiar
          </button>
        </div>

        {error && (
          <ErpState kind="error" title="No se pudo actualizar el stock" description={error} onRetry={() => void cargarStock()} />
        )}

        <div className="stockv2-valuation-note">
          <strong>
            Valorización actual:
          </strong>
          {" "}
          el costo promedio se calcula con
          los lotes que conservan saldo y el
          valor de stock corresponde a la
          existencia física actual.
        </div>

        <div id="stock-resultados" className="erp-mobile-only">{pagination}</div>
        {cargando ? <ErpState kind="loading" title="Cargando stock…" /> : <ErpDataTable rows={stock?.items ?? []} rowKey={item => `${item.almacen_id}:${item.producto_id}`} caption="Existencias por producto y almacén" paginado={false} mobileActionKey="c7" mobileSummary={item => <>
          <strong>{item.codigo} · {item.descripcion}</strong>
          <span>{item.almacen_codigo} · {formatearCantidad(item.cantidad)} {item.unidad}</span>
          <ErpStatusBadge tone={item.estado_stock === 'AGOTADO' ? 'danger' : item.estado_stock === 'BAJO_MINIMO' ? 'warning' : 'success'}>{item.estado_stock === 'AGOTADO' ? 'Agotado' : item.estado_stock === 'BAJO_MINIMO' ? 'Bajo mínimo' : 'OK'}{Number(item.faltante_minimo) > 0 && ` · Reponer ${formatearCantidad(item.faltante_minimo)} ${item.unidad}`}</ErpStatusBadge>
        </>} columns={[
          { key: 'c0', label: 'Almacén', render: item => <><span className="stockv2-warehouse">
                        {item.almacen_codigo}
                      </span></> },
          { key: 'c1', label: 'Código', render: item => <>{item.codigo}</> },
          { key: 'c2', label: 'Descripción', render: item => <><div className="stockv2-description">
                        {item.descripcion}
                      </div></> },
          { key: 'c3', label: 'Marca', render: item => <>{item.marca || "—"}</> },
          { key: 'c4', label: 'Unidad', render: item => <>{item.unidad}</> },
          { key: 'c6', label: 'Cantidad actual', className: 'n', render: item => <>{formatearCantidad(
                        item.cantidad,
                      )}</> },
          { key: 'c7', label: 'Stock mínimo', className: 'n', render: item => <>{puedeEditarMinimo && item.stock_id !== null && editandoMinimo ===
                      item.stock_id ? (
                        <div className="stockv2-minimum-editor">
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
                            className="erp-button"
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
                            className="erp-button"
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
                          className="erp-button"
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
                      ) : <span>{formatearCantidad(item.stock_minimo)}</span>}</> },
          { key: 'c8', label: 'Estado', render: item => <><ErpStatusBadge tone={item.estado_stock === 'AGOTADO' ? 'danger' : item.estado_stock === 'BAJO_MINIMO' ? 'warning' : 'success'}>
                        {item.estado_stock ===
                        "AGOTADO"
                          ? "Agotado"
                          : item.estado_stock ===
                              "BAJO_MINIMO"
                            ? "Bajo mínimo"
                            : "OK"}
                      </ErpStatusBadge>

                      {Number(
                        item.faltante_minimo,
                      ) > 0 && (
                        <small className="stockv2-shortage">
                          Faltan{" "}
                          {formatearCantidad(
                            item.faltante_minimo,
                          )}{" "}
                          para el mínimo
                        </small>
                      )}</> },
          { key: 'c9', label: 'Reposición', className: 'n', render: item => <>{Number(
                        item.faltante_minimo,
                      ) > 0 ? (
                        <span className="stockv2-replenishment">
                          Reponer{" "}
                          {formatearCantidad(
                            item.faltante_minimo,
                          )}
                        </span>
                      ) : (
                        <span className="stockv2-replenishment is-none">
                          —
                        </span>
                      )}</> },
          { key: 'c10', label: 'Costo promedio', className: 'n', render: item => <>{formatearMoneda(
                        item.costo_promedio_actual,
                      )}</> },
          { key: 'c11', label: 'Valor stock', className: 'n', render: item => <>{formatearMoneda(
                        item.valor_stock,
                      )}</> }        ]} />}

        {pagination}
      </section>
    </div>
  );
}
