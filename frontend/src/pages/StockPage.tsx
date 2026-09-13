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
} from "react";

import {
  obtenerAlmacenesStock,
  obtenerStock,
} from "../api/stock";
import type {
  AlmacenStock,
  StockListado,
} from "../types/stock";

import "./StockPage.css";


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


export function StockPage() {
  const [stock, setStock] =
    useState<StockListado | null>(null);

  const [almacenes, setAlmacenes] =
    useState<AlmacenStock[]>([]);

  const [buscarInput, setBuscarInput] =
    useState("");

  const [buscar, setBuscar] =
    useState("");

  const [almacen, setAlmacen] =
    useState("");

  const [
    soloDisponibles,
    setSoloDisponibles,
  ] = useState(false);

  const [pagina, setPagina] =
    useState(1);

  const [cargando, setCargando] =
    useState(true);

  const [error, setError] =
    useState<string | null>(null);


  const cargarStock = useCallback(
    async () => {
      setCargando(true);
      setError(null);

      try {
        const resultado =
          await obtenerStock({
            buscar:
              buscar || undefined,
            almacen:
              almacen || undefined,
            solo_disponibles:
              soloDisponibles,
            pagina,
            limite: LIMITE,
          });

        setStock(resultado);
      } catch {
        setError(
          "No se pudo cargar el stock. " +
            "Verifica la conexión con el servidor.",
        );
      } finally {
        setCargando(false);
      }
    },
    [
      buscar,
      almacen,
      soloDisponibles,
      pagina,
    ],
  );


  useEffect(() => {
    obtenerAlmacenesStock()
      .then(setAlmacenes)
      .catch(() => {
        setError(
          "No se pudieron cargar los almacenes.",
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


  const limpiarFiltros = () => {
    setBuscarInput("");
    setBuscar("");
    setAlmacen("");
    setSoloDisponibles(false);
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

      <section className="stock-summary">
        <article className="stock-summary-card">
          <div className="stock-summary-icon">
            <IconStockBuscar size={21} />
          </div>

          <div>
            <span>Registros</span>
            <strong>
              {stock?.total ?? "—"}
            </strong>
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
          </div>
        </article>
      </section>

      <section className="stock-panel">
        <div className="stock-filters">
          <div className="stock-search">
            <IconBuscar size={18} />

            <input
              type="search"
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
            Solo disponibles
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
          <div className="stock-error">
            {error}
          </div>
        )}

        <div className="stock-table-wrap">
          <table className="stock-table">
            <thead>
              <tr>
                <th>Almacén</th>
                <th>Código</th>
                <th>Descripción</th>
                <th>Marca</th>
                <th>Unidad</th>

                <th className="stock-number">
                  Cantidad
                </th>

                <th className="stock-number">
                  Reservado
                </th>

                <th className="stock-number">
                  Disponible
                </th>
              </tr>
            </thead>

            <tbody>
              {cargando ? (
                <tr>
                  <td
                    colSpan={8}
                    className="stock-empty"
                  >
                    Cargando stock...
                  </td>
                </tr>
              ) : stock?.items.length ? (
                stock.items.map((item) => (
                  <tr key={item.stock_id}>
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

                    <td className="stock-number">
                      {formatearCantidad(
                        item.reservado,
                      )}
                    </td>

                    <td
                      className={
                        "stock-number " +
                        "stock-available"
                      }
                    >
                      {formatearCantidad(
                        item.disponible,
                      )}
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td
                    colSpan={8}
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
