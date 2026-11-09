import { ErpPagination } from '../components/erp/ErpDataTable';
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
  buscarStockEntrega,
} from "../api/entregas";

import {
  registrarAjusteNegativo,
  registrarAjustePositivo,
  simularAjusteNegativo,
  simularAjustePositivo,
} from "../api/ajustes";

import type {
  CompraProducto,
} from "../types/compra";

import type {
  EntregaStockItem,
} from "../types/entrega";

import type {
  AjusteCrear,
  AjusteRespuesta,
  AjusteTipo,
} from "../types/ajuste";

import {
  IconBuscar,
  IconCantidad,
  IconConfirmar,
  IconCosto,
  IconEliminar,
  IconProducto,
  IconSimular,
  IconStockEvolucion,
} from "../ui/iconBank";

import "./AjustesPage.css";
import { ErpPageHeader, ErpState } from '../components/erp/ErpFeedback';
import { Link } from 'react-router-dom';
import { puedeInventario, useCapacidadesInventario } from '../hooks/useCapacidadesInventario';
import { useErpConfirmation } from '../components/erp/useErpConfirmation';


interface ProductoAjuste {
  producto_id: number;
  codigo: string;
  descripcion: string;
  marca: string | null;
  unidad: string;
  disponible: number | null;
}


interface LineaAjuste {
  producto: ProductoAjuste;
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
  const numero = Number(valor);

  return Number.isFinite(numero)
    ? numero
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


function normalizarProductoCompra(
  producto: CompraProducto,
): ProductoAjuste {
  return {
    producto_id: producto.id,
    codigo: producto.codigo,
    descripcion: producto.descripcion,
    marca: producto.marca,
    unidad: producto.unidad,
    disponible: null,
  };
}


function normalizarStock(
  item: EntregaStockItem,
): ProductoAjuste {
  return {
    producto_id: item.producto_id,
    codigo: item.codigo,
    descripcion: item.descripcion,
    marca: item.marca,
    unidad: item.unidad,
    disponible: aNumero(item.disponible),
  };
}


export default function AjustesPage() {
  const [paginaProductos, setPaginaProductos] = useState(1), [totalProductos, setTotalProductos] = useState(0);
  const { request: confirmarOperacion, dialog: dialogoOperacion } = useErpConfirmation();
  const envioEnCurso = useRef(false);
  const errorRef = useRef<HTMLDivElement>(null);
  const [versionProductos, setVersionProductos] = useState(0);
  const [
    tipo,
    setTipo,
  ] = useState<AjusteTipo>(
    "positivo",
  );
  // Only offer adjustment types the signed-in user can register (the server keeps the 403 for direct requests).
  const capacidadesInv = useCapacidadesInventario();
  const puedePositivo = puedeInventario(capacidadesInv, 'positivos.crear');
  const puedeNegativo = puedeInventario(capacidadesInv, 'negativos.crear');
  useEffect(() => { if (!puedePositivo && puedeNegativo) setTipo('negativo'); }, [puedePositivo, puedeNegativo]);

  const [
    fecha,
    setFecha,
  ] = useState(
    fechaLocalHoy(),
  );

  const [
    numeroDocumento,
    setNumeroDocumento,
  ] = useState("");

  const [
    motivo,
    setMotivo,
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
  ] = useState<ProductoAjuste[]>([]);

  const [
    lineas,
    setLineas,
  ] = useState<LineaAjuste[]>([]);

  const [
    simulacion,
    setSimulacion,
  ] = useState<AjusteRespuesta | null>(
    null,
  );

  const [
    registrado,
    setRegistrado,
  ] = useState<AjusteRespuesta | null>(
    null,
  );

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

    const timer = window.setTimeout(
      () => {
        setCargandoProductos(true);

        const promesa =
          tipo === "positivo"
            ? consultarProductosCompra(
                busqueda.trim(), paginaProductos,
              ).then(
                (resultado) => { if (activo) setTotalProductos(resultado.total); return resultado.items.map(normalizarProductoCompra); },
              )
            : buscarStockEntrega(
                busqueda.trim(),
              ).then(
                (resultado) =>
                  resultado.items.map(
                    normalizarStock,
                  ),
              );

        void promesa
          .then((resultado) => {
            if (activo) {
              setProductos(resultado);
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
  }, [
    paginaProductos,
    busqueda,
    tipo,
    versionProductos,
  ]);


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
    setRegistrado(null);
  };


  const cambiarTipo = (
    nuevoTipo: AjusteTipo,
  ) => {
    if (nuevoTipo === tipo || procesando) return;
    setCargandoProductos(true);
    setTipo(nuevoTipo);
    setBusqueda("");
    setProductos([]);
    setLineas([]);
    setError(null);
    setSimulacion(null);
    setRegistrado(null);
  };


  const agregarProducto = (
    producto: ProductoAjuste,
  ) => {
    const existe =
      lineas.some(
        (linea) =>
          linea.producto.producto_id
          === producto.producto_id,
      );

    if (existe) {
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
            linea.producto.producto_id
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
            linea.producto.producto_id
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
    (): AjusteCrear | null => {
      setError(null);

      if (!fecha) {
        setError(
          "Selecciona la fecha.",
        );
        return null;
      }

      if (!numeroDocumento.trim()) {
        setError(
          "Ingresa el número de documento.",
        );
        return null;
      }

      if (motivo.trim().length < 3) {
        setError(
          "Ingresa un motivo de al menos 3 caracteres.",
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
        lineas.map(
          (linea) => ({
            producto_id:
              linea.producto.producto_id,
            cantidad:
              aNumero(linea.cantidad),
          }),
        );

      if (
        detalles.some(
          (detalle) =>
            detalle.cantidad <= 0,
        )
      ) {
        setError(
          "Todas las cantidades deben ser mayores que cero.",
        );
        return null;
      }

      if (tipo === "negativo") {
        const excedida =
          lineas.find(
            (linea) => {
              const disponible =
                linea.producto.disponible;

              if (disponible === null) {
                return false;
              }

              return (
                aNumero(linea.cantidad)
                > disponible
              );
            },
          );

        if (excedida) {
          setError(
            `La cantidad de ${excedida.producto.codigo} supera el stock disponible.`,
          );
          return null;
        }
      }

      return {
        fecha,
        numero_documento:
          numeroDocumento.trim(),
        motivo:
          motivo.trim(),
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
          tipo === "positivo"
            ? await simularAjustePositivo(
                datos,
              )
            : await simularAjusteNegativo(
                datos,
              );

        setSimulacion(resultado);
        setRegistrado(null);
      } catch (err: unknown) {
        setSimulacion(null);

        setError(
          obtenerMensajeError(
            err,
            "No se pudo simular el ajuste.",
          ),
        );
      } finally {
        setProcesando(false);
      }
    };


  const registrarAjuste =
    async () => {
      if (envioEnCurso.current) return;
      const datos =
        construirPayload();

      if (!datos || !simulacion) {
        return;
      }

      envioEnCurso.current = true;
      const continuar = await confirmarOperacion({ title: tipo === 'positivo' ? 'Aumentar stock' : 'Disminuir stock', destructive: tipo === 'negativo', confirmLabel: 'Registrar ajuste',
        body: <><p>Documento: {datos.numero_documento}. Motivo: {datos.motivo}.</p>
          <ul>{lineas.map(linea => <li key={linea.producto.producto_id}>{linea.producto.descripcion}: {tipo === 'positivo' ? '+' : '−'}{linea.cantidad} {linea.producto.unidad}</li>)}</ul>
          <p>Valor simulado: {mostrarDinero(simulacion.costo_total)}. El servidor validará el stock y aplicará la valorización correspondiente.</p></> });

      if (!continuar) {
        envioEnCurso.current = false;
        return;
      }

      setProcesando(true);

      try {
        const resultado =
          tipo === "positivo"
            ? await registrarAjustePositivo(
                datos,
              )
            : await registrarAjusteNegativo(
                datos,
              );

        setRegistrado(resultado);
        setSimulacion(null);
        setLineas([]);
        setBusqueda("");
      } catch (err: unknown) {
        setError(
          obtenerMensajeError(
            err,
            "No se pudo registrar el ajuste.",
          ),
        );
      } finally {
        setProcesando(false);
        envioEnCurso.current = false;
      }
    };


  const nuevoAjuste = () => {
    setCargandoProductos(true);
    setVersionProductos(actual => actual + 1);
    setFecha(fechaLocalHoy());
    setNumeroDocumento("");
    setMotivo("");
    setObservacion("");
    setBusqueda("");
    setProductos([]);
    setLineas([]);
    setSimulacion(null);
    setRegistrado(null);
    setError(null);
  };


  const respuestaVisible =
    simulacion ?? registrado;


  useEffect(() => { if (error) errorRef.current?.focus(); }, [error]);
  if (!puedePositivo && !puedeNegativo) return (
    <div className="ajustes-page erp-page">
      <ErpPageHeader module="Almacén" title="Ajustes de inventario" description="Registra diferencias físicas con motivo, simulación y valorización del servidor." />
      <ErpState kind="empty" title="Tu cuenta no puede registrar ajustes" description="Puedes consultar los ajustes ya registrados en Movimientos (tipo Ajuste)." />
      <p className="ajustes-solo-lectura"><Link className="erp-button" to="/almacen/movimientos">Consultar movimientos</Link></p>
    </div>
  );
  return (
    <div className="ajustes-page erp-page" aria-busy={procesando}>
      {dialogoOperacion}
      <ErpPageHeader module="Almacén" title="Ajustes de inventario" description="Registra diferencias físicas con motivo, simulación y valorización del servidor." />

      {error && (
        <div ref={errorRef} tabIndex={-1}><ErpState kind="error" title="Revisa el ajuste" description={error} /></div>
      )}

      {registrado && (
        <div className="ajustes-alert success" role="status">
          <div>
            <strong>
              Ajuste registrado
            </strong>

            <span>
              Movimiento #
              {registrado.movimiento_id}
              {" · "}
              {mostrarDinero(
                registrado.costo_total,
              )}
            </span>
          </div>

          <button
            type="button"
            onClick={nuevoAjuste}
          >
            Nuevo ajuste
          </button>
        </div>
      )}

      <section className="ajustes-card">
        <div className="ajustes-section-title">
          <strong>
            Tipo de ajuste
          </strong>

          <span>
            Selecciona si el conteo f&iacute;sico
            requiere aumentar o disminuir stock.
          </span>
        </div>

        <div className="ajustes-type-grid">
          <button
            type="button"
            className={
              tipo === "positivo"
                ? "ajustes-type active positive"
                : "ajustes-type"
            }
            aria-pressed={tipo === 'positivo'}
            disabled={procesando || !puedePositivo}
            onClick={() => {
              cambiarTipo("positivo");
            }}
          >
            <span className="ajustes-type-symbol">
              +
            </span>

            <span>
              <strong>
                Aumentar stock
              </strong>

              <small>
                Ajuste positivo
              </small>
            </span>
          </button>

          <button
            type="button"
            className={
              tipo === "negativo"
                ? "ajustes-type active negative"
                : "ajustes-type"
            }
            aria-pressed={tipo === 'negativo'}
            disabled={procesando || !puedeNegativo}
            onClick={() => {
              cambiarTipo("negativo");
            }}
          >
            <span className="ajustes-type-symbol">
              -
            </span>

            <span>
              <strong>
                Disminuir stock
              </strong>

              <small>
                Ajuste negativo por FIFO
              </small>
            </span>
          </button>
        </div>
      </section>

      <section className="ajustes-card">
        <div className="ajustes-section-title">
          <strong>
            Datos del ajuste
          </strong>

          <span>
            El documento y el motivo permiten
            justificar la correcci&oacute;n.
          </span>
        </div>

        <div className="ajustes-form-grid">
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

          <label>
            <span>
              N.&deg; de documento *
            </span>

            <input
              value={numeroDocumento}
              maxLength={60}
              placeholder="Ej. AJ-0001"
              onChange={(event) => {
                setNumeroDocumento(
                  event.target.value,
                );
                invalidarSimulacion();
              }}
            />
          </label>

          <label className="ajustes-field-wide">
            <span>Motivo *</span>

            <input
              value={motivo}
              maxLength={500}
              placeholder={
                tipo === "positivo"
                  ? "Ej. Sobrante detectado en inventario fisico"
                  : "Ej. Faltante detectado en inventario fisico"
              }
              onChange={(event) => {
                setMotivo(
                  event.target.value,
                );
                invalidarSimulacion();
              }}
            />
          </label>

          <label className="ajustes-field-wide">
            <span>
              Observaci&oacute;n
            </span>

            <textarea
              rows={3}
              value={observacion}
              maxLength={1000}
              placeholder="Detalle opcional del ajuste"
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

      <section className="ajustes-card">
        <div className="ajustes-section-title">
          <strong>
            Agregar productos
          </strong>

          <span>
            {tipo === "positivo"
              ? "Busca el producto que debe aumentar."
              : "Solo se muestran productos con stock disponible."}
          </span>
        </div>

        <div className="ajustes-search">
          <IconBuscar size={17} />

          <input
            value={busqueda}
            type="search"
            aria-label="Buscar productos para ajuste"
            placeholder="Buscar por codigo, descripcion o marca"
            onChange={(event) => {
              setPaginaProductos(1); setCargandoProductos(true); setBusqueda(
                event.target.value,
              );
            }}
          />
        </div>

        {tipo === "positivo" && <ErpPagination page={paginaProductos} pages={Math.ceil(totalProductos / 50)} total={totalProductos} disabled={cargandoProductos} onChange={p => { setPaginaProductos(p); setCargandoProductos(true); }} />}
        {cargandoProductos ? (
          <ErpState kind="loading" title="Cargando productos…" />
        ) : productos.length === 0 ? <ErpState kind="empty" title="Sin productos disponibles" description="Prueba otra búsqueda. Los ajustes negativos requieren stock disponible." /> : (
          <div className="ajustes-products" role="region" aria-label="Productos encontrados" tabIndex={0}>
            {productos.map(
              (producto) => {
                const agregado =
                  lineas.some(
                    (linea) =>
                      linea.producto.producto_id
                      === producto.producto_id,
                  );

                return (
                  <button
                    key={producto.producto_id}
                    type="button"
                    className="ajustes-product"
                    disabled={agregado}
                    onClick={() => {
                      agregarProducto(
                        producto,
                      );
                    }}
                  >
                    <div>
                      <strong>
                        {producto.codigo}
                      </strong>

                      <span>
                        {producto.descripcion}
                      </span>

                      <small>
                        {producto.marca
                          || "Sin marca"}
                        {" · "}
                        {producto.unidad}
                      </small>
                    </div>

                    <div className="ajustes-product-side">
                      {producto.disponible
                        !== null && (
                        <span>
                          Disponible:{" "}
                          <strong>
                            {mostrarCantidad(
                              producto.disponible,
                            )}
                          </strong>
                        </span>
                      )}

                      <b>
                        {agregado
                          ? "Agregado"
                          : "Agregar"}
                      </b>
                    </div>
                  </button>
                );
              },
            )}

            {!productos.length && (
              <div className="ajustes-empty">
                No se encontraron productos.
              </div>
            )}
          </div>
        )}
      </section>

      <section className="ajustes-card">
        <div className="ajustes-section-title">
          <strong>
            Productos del ajuste
          </strong>

          <span>
            Ingresa la cantidad real que debe
            corregirse.
          </span>
        </div>

        {lineas.length === 0 ? (
          <div className="ajustes-empty">
            Todav&iacute;a no agregaste productos.
          </div>
        ) : (
          <div className="ajustes-lines">
            {lineas.map(
              (linea) => (
                <div
                  key={
                    linea.producto.producto_id
                  }
                  className="ajustes-line"
                >
                  <div className="ajustes-line-product">
                    <strong>
                      {linea.producto.codigo}
                    </strong>

                    <span>
                      {linea.producto.descripcion}
                    </span>

                    {tipo === "negativo"
                      && linea.producto
                        .disponible !== null && (
                        <small>
                          Disponible:{" "}
                          {mostrarCantidad(
                            linea.producto
                              .disponible,
                          )}{" "}
                          {linea.producto.unidad}
                        </small>
                      )}
                  </div>

                  <label className="ajustes-quantity">
                    <span>
                      Cantidad
                    </span>

                    <input
                      type="text"
                      aria-label={`Cantidad de ajuste de ${linea.producto.descripcion} (${linea.producto.unidad})`}
                      inputMode={
                        esUnidadEntera(
                          linea.producto.unidad,
                        )
                          ? "numeric"
                          : "decimal"
                      }
                      value={linea.cantidad}
                      onChange={(event) => {
                        cambiarCantidad(
                          linea.producto
                            .producto_id,
                          sanitizarCantidad(
                        event.target.value,
                        linea.producto.unidad,
                      ),
                        );
                      }}
                    />
                  </label>

                  <button
                    type="button"
                    className="ajustes-remove"
                    aria-label="Quitar producto"
                    onClick={() => {
                      quitarProducto(
                        linea.producto
                          .producto_id,
                      );
                    }}
                  >
                    <IconEliminar size={16} />
                  </button>
                </div>
              ),
            )}
          </div>
        )}

        <div className="ajustes-summary">
          <div>
            <IconProducto size={19} />

            <span>
              <small>Productos</small>
              <strong>
                {lineas.length}
              </strong>
            </span>
          </div>

          <div>
            <IconCantidad size={19} />

            <span>
              <small>
                Cantidad total
              </small>
              <strong>
                {mostrarCantidad(
                  cantidadTotal,
                )}
              </strong>
            </span>
          </div>

          <div>
            <IconStockEvolucion
              size={19}
            />

            <span>
              <small>
                Movimiento
              </small>
              <strong>
                {tipo === "positivo"
                  ? "Entrada"
                  : "Salida"}
              </strong>
            </span>
          </div>
        </div>

        <div className="ajustes-actions">
          <button
            type="button"
            className="ajustes-secondary"
            disabled={
              procesando
              || lineas.length === 0
            }
            onClick={
              ejecutarSimulacion
            }
          >
            <IconSimular size={17} />

            {procesando
              ? "Procesando..."
              : "Simular ajuste"}
          </button>
        </div>
      </section>

      {respuestaVisible && (
        <section className="ajustes-card">
          <div className="ajustes-section-title">
            <strong>
              {registrado
                ? "Resultado registrado"
                : "Simulación"}
            </strong>

            <span>
              Revisa cantidades, valorizaci&oacute;n
              y stock resultante.
            </span>
          </div>

          <div className="ajustes-result-summary">
            <div>
              <IconProducto size={20} />

              <span>
                <small>Productos</small>
                <strong>
                  {
                    respuestaVisible
                      .total_productos
                  }
                </strong>
              </span>
            </div>

            <div>
              <IconCantidad size={20} />

              <span>
                <small>
                  Cantidad total
                </small>
                <strong>
                  {mostrarCantidad(
                    respuestaVisible
                      .cantidad_total,
                  )}
                </strong>
              </span>
            </div>

            <div>
              <IconCosto size={20} />

              <span>
                <small>
                  Valor total
                </small>
                <strong>
                  {mostrarDinero(
                    respuestaVisible
                      .costo_total,
                  )}
                </strong>
              </span>
            </div>
          </div>

          <div className="ajustes-results">
            {respuestaVisible.detalles.map(
              (detalle) => (
                <article
                  key={detalle.detalle_id}
                  className="ajustes-result"
                >
                  <div className="ajustes-result-head">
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

                  <div className="ajustes-stock-flow">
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

                    <span className="ajustes-arrow">
                      &rarr;
                    </span>

                    <div>
                      <span>
                        {tipo === "positivo"
                          ? "+ Ajuste"
                          : "- Ajuste"}
                      </span>

                      <strong>
                        {mostrarCantidad(
                          detalle.cantidad,
                        )}
                      </strong>
                    </div>

                    <span className="ajustes-arrow">
                      &rarr;
                    </span>

                    <div>
                      <span>
                        Stock despu&eacute;s
                      </span>

                      <strong>
                        {mostrarCantidad(
                          detalle.stock_nuevo,
                        )}
                      </strong>
                    </div>
                  </div>

                  {"metodo_valorizacion" in detalle ? (
                    <div className="ajustes-detail-meta">
                      <span>
                        Costo unitario:{" "}
                        <strong>
                          {mostrarDinero(
                            detalle
                              .costo_unitario,
                          )}
                        </strong>
                      </span>

                      <span>
                        M&eacute;todo:{" "}
                        <strong>
                          {
                            detalle
                              .metodo_valorizacion
                          }
                        </strong>
                      </span>
                    </div>
                  ) : (
                    <>
                      <div className="ajustes-detail-meta">
                        <span>
                          Costo promedio:{" "}
                          <strong>
                            {mostrarDinero(
                              detalle
                                .costo_unitario_promedio,
                            )}
                          </strong>
                        </span>

                        <span>
                          Lotes FIFO:{" "}
                          <strong>
                            {
                              detalle
                                .lotes_consumidos
                            }
                          </strong>
                        </span>
                      </div>

                      {detalle.fifo.length > 0 && (
                        <details className="ajustes-fifo">
                          <summary>
                            Ver consumo FIFO
                          </summary>

                          <div>
                            {detalle.fifo.map(
                              (fila) => (
                                <span
                                  key={
                                    fila.lote_id
                                  }
                                >
                                  Lote #
                                  {fila.lote_id}
                                  {" · "}
                                  {mostrarCantidad(
                                    fila
                                      .cantidad_consumida,
                                  )}
                                  {" · "}
                                  {mostrarDinero(
                                    fila
                                      .costo_unitario_real,
                                  )}
                                </span>
                              ),
                            )}
                          </div>
                        </details>
                      )}
                    </>
                  )}
                </article>
              ),
            )}
          </div>

          {simulacion && (
            <div className="ajustes-confirm-box">
              <span>
                La simulaci&oacute;n no ha modificado
                el inventario.
              </span>

              <button
                type="button"
                className="ajustes-primary"
                disabled={procesando}
                onClick={registrarAjuste}
              >
                <IconConfirmar size={17} />

                {procesando
                  ? "Registrando..."
                  : "Registrar ajuste"}
              </button>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
