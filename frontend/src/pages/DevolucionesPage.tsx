import { ErpPagination } from '../components/erp/ErpDataTable';
import { EvidenciasOperaciones } from '../components/AdjuntosOperativos';
import {
  esUnidadEntera,
  sanitizarCantidad,
} from "../utils/cantidades";

import {
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import {
  consultarProductosCompra,
} from "../api/compras";

import {
  registrarDevolucion,
  simularDevolucion,
} from "../api/devoluciones";

import {
  listarProyectos,
} from "../api/proyectos";

import type {
  CompraProducto,
} from "../types/compra";

import type {
  DevolucionCrear,
  DevolucionRespuesta,
} from "../types/devolucion";

import type {
  Proyecto,
} from "../types/proyecto";

import {
  IconBuscar,
  IconCerrar,
  IconConfirmar,
  IconCantidad,
  IconCosto,
  IconEliminar,
  IconProducto,
  IconSimular,
  IconStockArrow,
  IconStockDisponible,
  IconStockEvolucion,
} from "../ui/iconBank";

import { CompraCombobox } from "../components/compras/CompraCombobox";
import "./DevolucionesPage.css";
import { ErpPageHeader, ErpState } from '../components/erp/ErpFeedback';
import { useErpConfirmation } from '../components/erp/useErpConfirmation';


interface LineaDevolucion {
  producto: CompraProducto;
  cantidad: string;
}


function fechaLocalHoy(): string {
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


function aNumero(
  valor: string | number,
): number {
  const resultado = Number(valor);

  return Number.isFinite(resultado)
    ? resultado
    : 0;
}


function mostrarCantidad(
  valor: string | number,
): string {
  return aNumero(valor).toLocaleString(
    "es-PE",
    {
      maximumFractionDigits: 4,
    },
  );
}


function mostrarDinero(
  valor: string | number,
): string {
  return aNumero(valor).toLocaleString(
    "es-PE",
    {
      style: "currency",
      currency: "PEN",
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    },
  );
}


function obtenerMensajeError(
  error: unknown,
  fallback: string,
): string {
  if (
    typeof error === "object"
    && error !== null
    && "response" in error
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

    if (
      typeof response?.data?.detail
      === "string"
    ) {
      return response.data.detail;
    }
  }

  return fallback;
}


export default function DevolucionesPage() {
  const [paginaProductos, setPaginaProductos] = useState(1), [totalProductos, setTotalProductos] = useState(0);
  const { request: confirmarOperacion, dialog: dialogoOperacion } = useErpConfirmation();
  const envioEnCurso = useRef(false);
  const errorRef = useRef<HTMLDivElement>(null);
  const [aviso, setAviso] = useState('');
  const [
    fecha,
    setFecha,
  ] = useState(
    fechaLocalHoy(),
  );

  const [
    proyectoId,
    setProyectoId,
  ] = useState("");

  const [
    busquedaProyecto,
    setBusquedaProyecto,
  ] = useState("");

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
    proyectos,
    setProyectos,
  ] = useState<Proyecto[]>([]);

  const [
    productos,
    setProductos,
  ] = useState<CompraProducto[]>([]);

  const [
    lineas,
    setLineas,
  ] = useState<LineaDevolucion[]>([]);

  const [
    simulacion,
    setSimulacion,
  ] = useState<
    DevolucionRespuesta | null
  >(null);

  const [
    registrada,
    setRegistrada,
  ] = useState<
    DevolucionRespuesta | null
  >(null);

  const [
    cargandoProyectos,
    setCargandoProyectos,
  ] = useState(true);

  const [
    cargandoProductos,
    setCargandoProductos,
  ] = useState(true);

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


  useEffect(() => {
    let activo = true;

    void listarProyectos({
      soloActivos: true,
    })
      .then((resultado) => {
        if (!activo) {
          return;
        }

        setProyectos(resultado);
      })
      .catch(() => {
        if (activo) {
          setError(
            "No se pudieron cargar los proyectos.",
          );
        }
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

    const timer = window.setTimeout(
      () => {
        setCargandoProductos(true);

        void consultarProductosCompra(
          busqueda.trim(), paginaProductos,
        )
          .then((resultado) => {
            if (activo) {
              setProductos(resultado.items); setTotalProductos(resultado.total);
            }
          })
          .catch(() => {
            if (activo) {
              setProductos([]);

              setError(
                "No se pudieron cargar los productos.",
              );
            }
          })
          .finally(() => {
            if (activo) {
              setCargandoProductos(false);
            }
          });
      },
      250,
    );

    return () => {
      activo = false;
      window.clearTimeout(timer);
    };
  }, [busqueda, paginaProductos]);


  const proyectoSeleccionado =
    useMemo(
      () =>
        proyectos.find(
          (proyecto) =>
            String(proyecto.id)
            === proyectoId,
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
            ? [...proyectos]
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
            (a, b) =>
              a.nombre.localeCompare(
                b.nombre,
                "es-PE",
              ),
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
          (total, linea) =>
            total
            + aNumero(linea.cantidad),
          0,
        ),
      [lineas],
    );


  const invalidarSimulacion = () => {
    setSimulacion(null);
    setRegistrada(null);
  };


  const agregarProducto = (
    producto: CompraProducto,
  ) => {
    if (
      lineas.some(
        (linea) =>
          linea.producto.id
          === producto.id,
      )
    ) {
      return;
    }

    setLineas(
      (actual) => [
        ...actual,
        {
          producto,
          cantidad: "",
        },
      ],
    );

    invalidarSimulacion();
  };


  const quitarProducto = (
    productoId: number,
  ) => {
    setLineas(
      (actual) =>
        actual.filter(
          (linea) =>
            linea.producto.id
            !== productoId,
        ),
    );

    invalidarSimulacion();
  };


  const cambiarCantidad = (
    productoId: number,
    valor: string,
  ) => {
    setLineas(
      (actual) =>
        actual.map(
          (linea) =>
            linea.producto.id
            === productoId
              ? {
                  ...linea,
                  cantidad: valor,
                }
              : linea,
        ),
    );

    invalidarSimulacion();
  };


  const construirPayload =
    (): DevolucionCrear | null => {
      setError(null);

      if (!fecha) {
        setError(
          "Selecciona la fecha.",
        );
        return null;
      }

      if (!proyectoId) {
        setError(
          "Selecciona el proyecto de origen.",
        );
        return null;
      }

      if (!numeroDocumento.trim()) {
        setError(
          "Ingresa el número de documento.",
        );
        return null;
      }

      if (lineas.length === 0) {
        setError(
          "Agrega al menos un producto.",
        );
        return null;
      }

      const detalles =
        lineas.map((linea) => ({
          producto_id:
            linea.producto.id,
          cantidad:
            aNumero(linea.cantidad),
        }));

      const invalida =
        detalles.find(
          (detalle) =>
            detalle.cantidad <= 0,
        );

      if (invalida) {
        setError(
          "Todas las cantidades devueltas deben ser mayores que cero.",
        );
        return null;
      }

      return {
        fecha,
        proyecto_id:
          Number(proyectoId),

        tipo_documento:
          "GUIA_DEVOLUCION",

        numero_documento:
          numeroDocumento.trim(),

        observacion:
          observacion.trim()
          || null,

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
        const resultado =
          await simularDevolucion(
            datos,
          );

        setSimulacion(resultado);
        setRegistrada(null);
      } catch (err: unknown) {
        setSimulacion(null);

        setError(
          obtenerMensajeError(
            err,
            "No se pudo simular la devolución.",
          ),
        );
      } finally {
        setProcesando(false);
      }
    };


  const confirmarDevolucion =
    async () => {
      if (envioEnCurso.current) return;
      const datos =
        construirPayload();

      if (!datos || !simulacion) {
        return;
      }

      envioEnCurso.current = true;
      const continuar = await confirmarOperacion({ title: 'Registrar devolución', confirmLabel: 'Registrar devolución',
        body: <><p>Proyecto: {proyectos.find(item => item.id === datos.proyecto_id)?.nombre}. Documento: {datos.numero_documento}.</p>
          <ul>{lineas.map(linea => <li key={linea.producto.id}>{linea.producto.descripcion}: {linea.cantidad} {linea.producto.unidad}</li>)}</ul>
          <p>Valor simulado: {mostrarDinero(simulacion.costo_total)}. Confirma únicamente los productos recibidos físicamente. El servidor calculará el stock y costo final.</p></> });

      if (!continuar) {
        envioEnCurso.current = false;
        return;
      }

      setProcesando(true);

      try {
        const resultado =
          await registrarDevolucion(
            datos,
          );
        // INVENTARIO_FISICO_PENDIENTE
        if (!("movimiento_id" in resultado)) {
          nuevaDevolucion();
          setAviso(`${resultado.mensaje} Inventario: ${resultado.inventario_codigo}.`);
          return;
        }

        setRegistrada(resultado);
        setSimulacion(null);
        setLineas([]);
        setBusqueda("");
      } catch (err: unknown) {
        setError(
          obtenerMensajeError(
            err,
            "No se pudo registrar la devolución.",
          ),
        );
      } finally {
        setProcesando(false);
        envioEnCurso.current = false;
      }
    };


  const nuevaDevolucion = () => {
    setAviso('');
    setFecha(fechaLocalHoy());
    setProyectoId("");
    setBusquedaProyecto("");
    setNumeroDocumento("");
    setObservacion("");
    setBusqueda("");
    setLineas([]);
    setSimulacion(null);
    setRegistrada(null);
    setError(null);
  };


  useEffect(() => { if (error) errorRef.current?.focus(); }, [error]);
  return (
    <div className="devoluciones-page erp-page" aria-busy={procesando}>
      {dialogoOperacion}
      <ErpPageHeader module="Almacén" title="Devoluciones" description="Registra los materiales, herramientas o equipos que retornan físicamente desde un proyecto." actions={<EvidenciasOperaciones entidad="devoluciones" />} />
      {aviso && <p role="status" className="devoluciones-alert success">{aviso}</p>}

      {error && (
        <div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="Revisa la devolución" description={error} /></div>
      )}

      {registrada && (
        <div className="devoluciones-alert success" role="status">
          <IconConfirmar size={20} />
          <div>
            <strong>
              Devolución registrada
            </strong>

            <span>
              Movimiento #
              {registrada.movimiento_id}
              {" · "}
              {mostrarDinero(
                registrada.costo_total,
              )}
            </span>
          </div>

          <button
            type="button"
            onClick={nuevaDevolucion}
          >
            Nueva devolución
          </button>
        </div>
      )}

      <section className="devoluciones-card">
        <div className="devoluciones-section-title">
          <strong>
            Datos de la devolución
          </strong>

          <span>
            Indica desde que proyecto
            regresan los productos.
          </span>
        </div>

        <div className="devoluciones-form-grid">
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

          <div className="devoluciones-project-field">
            <CompraCombobox
              label="Proyecto de origen"
              required
              value={busquedaProyecto}
              placeholder="Buscar proyecto por nombre"
              loading={cargandoProyectos}
              error={error === 'Selecciona el proyecto de origen.' ? error : undefined}
              options={proyectosFiltrados.map(proyecto => ({ id: proyecto.id, label: proyecto.nombre }))}
              onChange={value => { setBusquedaProyecto(value); setProyectoId(""); invalidarSimulacion(); }}
              onSelect={id => { setProyectoId(String(id)); setBusquedaProyecto(proyectos.find(proyecto => proyecto.id === id)?.nombre ?? ""); invalidarSimulacion(); }}
            >
              {(busquedaProyecto || proyectoId) && <button type="button" className="compra-combobox-clear" aria-label="Limpiar proyecto" onMouseDown={event => event.preventDefault()} onClick={() => { setBusquedaProyecto(""); setProyectoId(""); invalidarSimulacion(); }}><IconCerrar size={16} aria-hidden="true" /></button>}
            </CompraCombobox>
          </div>

          <label>
            <span>
              Tipo de documento
            </span>

            <input
              value="Guía de devolución"
              readOnly
            />
          </label>

          <label>
            <span>
              Número de documento *
            </span>

            <input
              value={numeroDocumento}
              placeholder="Ej. DEV-000123"
              onChange={(event) => {
                setNumeroDocumento(
                  event.target.value,
                );
                invalidarSimulacion();
              }}
            />
          </label>

          <label className="devoluciones-full">
            <span>Observación</span>

            <textarea
              rows={3}
              value={observacion}
              placeholder="Detalle opcional de los productos que retornan"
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

      <section className="devoluciones-card">
        <div className="devoluciones-section-title">
          <strong>
            Agregar productos
          </strong>

          <span>
            Busca el producto que está
            regresando físicamente al
            almacén.
          </span>
        </div>

        <div className="devoluciones-product-search">
          <IconBuscar size={18} />

          <input
          className="devoluciones-search"
          type="search"
          aria-label="Buscar productos para devolución"
          value={busqueda}
          placeholder="Buscar por código, descripción o marca"
          onChange={event => { setPaginaProductos(1); setCargandoProductos(true); setBusqueda(event.target.value); }}
        />
        </div>

        <ErpPagination page={paginaProductos} pages={Math.ceil(totalProductos / 50)} total={totalProductos} disabled={cargandoProductos} onChange={p => { setPaginaProductos(p); setCargandoProductos(true); }} />
        {cargandoProductos ? (
          <ErpState kind="loading" title="Cargando productos…" />
        ) : productos.length === 0 ? <ErpState kind="empty" title="Sin productos" description="Prueba otra búsqueda en el catálogo de tu empresa." /> : (
          <div className="devoluciones-products" role="region" aria-label="Productos encontrados" tabIndex={0}>
            {productos.map(
              (producto) => {
                const agregado =
                  lineas.some(
                    (linea) =>
                      linea.producto.id
                      === producto.id,
                  );

                return (
                  <button
                    key={producto.id}
                    type="button"
                    disabled={agregado}
                    className="devoluciones-product"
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
                        {producto.descripcion}
                      </span>
                    </div>

                    <small>
                      {producto.marca
                        ? `${producto.marca} · `
                        : ""}
                      {producto.unidad}
                    </small>
                  </button>
                );
              },
            )}
          </div>
        )}
      </section>

      <section className="devoluciones-card">
        <div className="devoluciones-section-title">
          <strong>
            Productos que retornan
          </strong>

          <span>
            Registra solamente la cantidad
            que estás recibiendo
            físicamente.
          </span>
        </div>

        {lineas.length === 0 ? (
          <div className="devoluciones-empty">
            Aún no has agregado productos.
          </div>
        ) : (
          <div className="devoluciones-lines">
            {lineas.map(
              (linea) => (
                <div
                  className="devoluciones-line"
                  key={linea.producto.id}
                >
                  <div className="devoluciones-line-product">
                    <strong>
                      {linea.producto.codigo}
                    </strong>

                    <span>
                      {linea.producto.descripcion}
                    </span>

                    <small>
                      {linea.producto.unidad}
                    </small>
                  </div>

                  <label>
                    <span>
                      Cantidad devuelta
                    </span>

                    <input
                      type="text"
                      aria-label={`Cantidad devuelta de ${linea.producto.descripcion} (${linea.producto.unidad})`}
                      inputMode={
                        esUnidadEntera(
                          linea.producto.unidad,
                        )
                          ? "numeric"
                          : "decimal"
                      }
                      value={linea.cantidad}
                      onChange={(event) =>
                        cambiarCantidad(
                          linea.producto.id,
                          sanitizarCantidad(
                        event.target.value,
                        linea.producto.unidad,
                      ),
                        )
                      }
                    />
                  </label>

                  <button
                    type="button"
                    className="devoluciones-remove"
                    onClick={() =>
                      quitarProducto(
                        linea.producto.id,
                      )
                    }
                  >
                    <IconEliminar size={16} />
                    Quitar
                  </button>
                </div>
              ),
            )}
          </div>
        )}

        <div className="devoluciones-actions">
          <div>
            <span>
              Cantidad total
            </span>

            <strong>
              {mostrarCantidad(
                cantidadTotal,
              )}
            </strong>
          </div>

          <button
            type="button"
            className="devoluciones-primary"
            disabled={
              procesando
              || lineas.length === 0
            }
            onClick={
              ejecutarSimulacion
            }
          >
            <IconSimular size={17} />            {procesando
              ? "Procesando..."
              : "Simular devolución"}          </button>
        </div>
      </section>

      {simulacion && (
        <section className="devoluciones-card">
          <div className="devoluciones-section-title devoluciones-section-title-icon">
            <IconStockEvolucion size={20} />

            <div>
              <strong>Simulación</strong>

              <span>
              Revisa como quedara el stock
              antes de confirmar.              </span>
            </div>
          </div>

          <div className="devoluciones-summary">
            <div className="devoluciones-summary-card">
              <div className="devoluciones-summary-icon">
                <IconProducto size={20} />
              </div>

              <div className="devoluciones-summary-copy">
                <span>Productos</span>

                <strong>
                  {simulacion.total_productos}
                </strong>
              </div>
            </div>

            <div className="devoluciones-summary-card">
              <div className="devoluciones-summary-icon">
                <IconCantidad size={20} />
              </div>

              <div className="devoluciones-summary-copy">
                <span>Cantidad</span>

                <strong>
                  {mostrarCantidad(
                    simulacion.cantidad_total,
                  )}
                </strong>
              </div>
            </div>

            <div className="devoluciones-summary-card">
              <div className="devoluciones-summary-icon">
                <IconCosto size={20} />
              </div>

              <div className="devoluciones-summary-copy">
                <span>Valor total</span>

                <strong>
                  {mostrarDinero(
                    simulacion.costo_total,
                  )}
                </strong>
              </div>
            </div>
          </div>

          <div className="devoluciones-results">
            {simulacion.detalles.map(
              (detalle) => (
                <article
                  className="devoluciones-result"
                  key={detalle.producto_id}
                >
                  <div className="devoluciones-result-head">
                    <div>
                      <strong>
                        {detalle.codigo}
                      </strong>

                      <span>
                        {detalle.descripcion}
                      </span>
                    </div>

                    <strong>
                      {mostrarDinero(
                        detalle.costo_total,
                      )}
                    </strong>
                  </div>

                  <div className="devoluciones-stock-flow">
                    <div>
                      <span>
                        Stock antes
                      </span>

                      <strong>
                        {mostrarCantidad(
                          detalle.stock_anterior,
                        )}
                      </strong>
                    </div>

                    <IconStockArrow size={18} />

                    <div>
                      <span>
                        + Devolución
                      </span>

                      <strong>
                        {mostrarCantidad(
                          detalle.cantidad,
                        )}
                      </strong>
                    </div>

                    <IconStockArrow size={18} />

                    <div className="devoluciones-stock-final">
                      <IconStockDisponible
                        size={18}
                      />

                      <div>
                        <span>
                          Stock después
                        </span>

                        <strong>
                          {mostrarCantidad(
                            detalle.stock_nuevo,
                          )}
                        </strong>
                      </div>
                    </div>
                  </div>

                  <div className="devoluciones-cost">
                    Costo unitario:
                    {" "}
                    <strong>
                      {mostrarDinero(
                        detalle.costo_unitario,
                      )}
                    </strong>
                    {" · "}
                    Mayor costo histórico
                  </div>
                </article>
              ),
            )}
          </div>

          <div className="devoluciones-confirm">
            <div>
              <strong>
                Listo para registrar
              </strong>

              <span>
                El stock aumentará con las
                cantidades recibidas.
              </span>
            </div>

            <button
              type="button"
              className="devoluciones-primary"
              disabled={procesando}
              onClick={
                confirmarDevolucion
              }
            >
              <IconConfirmar size={17} />              Confirmar devolución            </button>
          </div>
        </section>
      )}

      {proyectoSeleccionado && (
        <div className="devoluciones-context">
          Proyecto:
          {" "}
          <strong>
            {proyectoSeleccionado.nombre}
          </strong>
        </div>
      )}

    </div>
  );
}
