import {
  Requerimientos,
} from "../components/compras/Requerimientos";

import {
  esUnidadEntera,
  sanitizarCantidad,
} from "../utils/cantidades";

import {
  IconActualizar,
  IconAgregar,
  IconAdvertencia,
  IconBuscar,
  IconCompras,
  IconEliminar,
  IconExito,
  IconProductoAgregar,
  IconSimular,
  IconCantidad,
  IconCosto,
  IconProducto,
} from "../ui/iconBank";
import {
  useEffect,
  useMemo,
  useState,
} from "react";
import {
  CompraDocumentosPanel,
} from "../components/CompraDocumentosPanel";


import {
  HistorialCompras,
} from "../components/compras/HistorialCompras";

import {
  Cotizaciones,
} from "../components/compras/Cotizaciones";

import {
  OrdenesCompra,
} from "../components/compras/OrdenesCompra";

import {
  NuevoProductoModal,
  NuevoProveedorModal,
} from "../components/ComprasAltaRapida";

import {
  buscarProductosCompra,
  obtenerAlmacenesCompra,
  obtenerProveedoresCompra,
  obtenerUnidadesCompra,
  registrarCompra,
  simularCompra,
  obtenerHistorialCompras,
} from "../api/compras";

import type {
  CompraAlmacen,
  CompraCrear,
  CompraProducto,
  CompraProveedor,
  CompraRespuesta,
  CompraHistorialItem,
} from "../types/compra";

import type {
  Cotizacion,
} from "../types/cotizacion";

import {
  useAuth,
} from "../auth/AuthContext";
import "./ComprasPage.css";


interface LineaCompra {
  producto: CompraProducto;
  cantidad: string;
  costo_unitario: string;
}


function fechaLocalActual(): string {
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


function dinero(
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
    },
  ).format(numero);
}


function numero(
  valor: string | number,
): string {
  const convertido = Number(valor);

  if (!Number.isFinite(convertido)) {
    return "0";
  }

  return new Intl.NumberFormat(
    "es-PE",
    {
      maximumFractionDigits: 4,
    },
  ).format(convertido);
}


function obtenerMensajeError(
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

  return (
    "Ocurrió un error al procesar " +
    "la compra."
  );
}


export function ComprasPage() {
  const { usuario } = useAuth();

  const [seccion, setSeccion] =
    useState<
      "registro" |
      "historial" |
      "requerimientos" |
      "cotizaciones" |
      "ordenes" |
      "pagos"
    >("registro");

  const puedeCrearMaestros =
    usuario?.rol === "ADMIN" ||
    usuario?.rol === "ALMACEN";

  const [fecha, setFecha] =
    useState(
      fechaLocalActual(),
    );

  const [
    proveedorId,
    setProveedorId,
  ] = useState("");

  const [
    almacenCodigo,
    setAlmacenCodigo,
  ] = useState("");

  const [
    documentoPendiente,
    setDocumentoPendiente,
  ] = useState(false);

  const [
    tipoDocumento,
    setTipoDocumento,
  ] = useState("FACTURA");

  const [
    numeroDocumento,
    setNumeroDocumento,
  ] = useState("");

  const [
    motivoPendiente,
    setMotivoPendiente,
  ] = useState("");

  const [
    observacion,
    setObservacion,
  ] = useState("");

  const [
    proveedores,
    setProveedores,
  ] = useState<CompraProveedor[]>([]);


  const [
    mostrarNuevoProveedor,
    setMostrarNuevoProveedor,
  ] = useState(false);

  const [
    mostrarNuevoProducto,
    setMostrarNuevoProducto,
  ] = useState(false);

  const [
    almacenes,
    setAlmacenes,
  ] = useState<CompraAlmacen[]>([]);

  const [
    productos,
    setProductos,
  ] = useState<CompraProducto[]>([]);


  const [
    unidades,
    setUnidades,
  ] = useState<string[]>([]);

  const [
    lineas,
    setLineas,
  ] = useState<LineaCompra[]>([]);

  const [
    busquedaProducto,
    setBusquedaProducto,
  ] = useState("");

  const [
    cargandoCatalogos,
    setCargandoCatalogos,
  ] = useState(true);

  const [
    buscandoProductos,
    setBuscandoProductos,
  ] = useState(false);

  const [
    procesando,
    setProcesando,
  ] = useState(false);

  const [
    error,
    setError,
  ] = useState<string | null>(null);

  const [
    simulacion,
    setSimulacion,
  ] = useState<CompraRespuesta | null>(
    null,
  );

  const [
    compraRegistrada,
    setCompraRegistrada,
  ] = useState<CompraRespuesta | null>(
    null,
  );


  const [
    historialCompras,
    setHistorialCompras,
  ] = useState<CompraHistorialItem[]>([]);


  const [
    cargandoHistorial,
    setCargandoHistorial,
  ] = useState(false);


  const [
    cotizacionesDisponibles,
    setCotizacionesDisponibles,
  ] = useState<Cotizacion[]>([]);


  const [
    cotizacionSeleccionadaOC,
    setCotizacionSeleccionadaOC,
  ] = useState<Cotizacion | null>(null);



  const totalCompra = useMemo(
    () => {
      return lineas.reduce(
        (acumulado, linea) => {
          const cantidad = Number(
            linea.cantidad,
          );

          const costo = Number(
            linea.costo_unitario,
          );

          if (
            !Number.isFinite(cantidad) ||
            !Number.isFinite(costo)
          ) {
            return acumulado;
          }

          return (
            acumulado +
            cantidad * costo
          );
        },
        0,
      );
    },
    [lineas],
  );


  const cantidadTotal = useMemo(
    () => {
      return lineas.reduce(
        (acumulado, linea) => {
          const cantidad = Number(
            linea.cantidad,
          );

          if (
            !Number.isFinite(cantidad)
          ) {
            return acumulado;
          }

          return (
            acumulado + cantidad
          );
        },
        0,
      );
    },
    [lineas],
  );


  const cargarCatalogos =
    async () => {
      setCargandoCatalogos(true);
      setError(null);

      try {
        const [
          listaProveedores,
          listaAlmacenes,
          listaProductos,
          listaUnidades,
        ] = await Promise.all([
          obtenerProveedoresCompra(),
          obtenerAlmacenesCompra(),
          buscarProductosCompra(),
          obtenerUnidadesCompra(),
        ]);

        setProveedores(
          listaProveedores,
        );

        setAlmacenes(
          listaAlmacenes,
        );

        setProductos(
          listaProductos,
        );

        setUnidades(
          listaUnidades,
        );

        if (
          !almacenCodigo &&
          listaAlmacenes.length > 0
        ) {
          setAlmacenCodigo(
            listaAlmacenes[0].codigo,
          );
        }
      } catch (e) {
        setError(
          obtenerMensajeError(e),
        );
      } finally {
        setCargandoCatalogos(false);
      }
    };


  useEffect(() => {
    void cargarCatalogos();
  }, []);


  useEffect(() => {
    if (seccion !== "historial") {
      return;
    }

    void cargarHistorialCompras();

  }, [seccion]);



  useEffect(() => {
    let cancelado = false;

    const temporizador =
      window.setTimeout(
        async () => {
          if (!cancelado) {
            setBuscandoProductos(
              true,
            );
          }

          try {
            const resultado =
              await buscarProductosCompra(
                busquedaProducto.trim(),
              );

            if (!cancelado) {
              setProductos(
                resultado,
              );
            }
          } catch (e) {
            if (!cancelado) {
              setError(
                obtenerMensajeError(e),
              );
            }
          } finally {
            if (!cancelado) {
              setBuscandoProductos(
                false,
              );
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
  }, [busquedaProducto]);


  const invalidarSimulacion =
    () => {
      setSimulacion(null);
      setCompraRegistrada(null);
    };


  const agregarProducto = (
    producto: CompraProducto,
  ) => {
    const existe = lineas.some(
      (linea) =>
        linea.producto.id ===
        producto.id,
    );

    if (existe) {
      setError(
        "Ese producto ya fue agregado " +
        "a la compra.",
      );

      return;
    }

    setLineas(
      (actuales) => [
        ...actuales,
        {
          producto,
          cantidad: "1",
          costo_unitario: "0",
        },
      ],
    );

    setError(null);
    invalidarSimulacion();
  };


  const actualizarLinea = (
    productoId: number,
    campo:
      | "cantidad"
      | "costo_unitario",
    valor: string,
  ) => {
    setLineas(
      (actuales) =>
        actuales.map(
          (linea) =>
            linea.producto.id ===
            productoId
              ? {
                  ...linea,
                  [campo]: valor,
                }
              : linea,
        ),
    );

    invalidarSimulacion();
  };


  const eliminarLinea = (
    productoId: number,
  ) => {
    setLineas(
      (actuales) =>
        actuales.filter(
          (linea) =>
            linea.producto.id !==
            productoId,
        ),
    );

    invalidarSimulacion();
  };


  const construirPayload =
    (): CompraCrear | null => {
      setError(null);

      if (!fecha) {
        setError(
          "Selecciona la fecha " +
          "de la compra.",
        );

        return null;
      }

      if (!proveedorId) {
        setError(
          "Selecciona un proveedor.",
        );

        return null;
      }

      if (!almacenCodigo) {
        setError(
          "Selecciona el almacén " +
          "de destino.",
        );

        return null;
      }

      if (!documentoPendiente) {
        if (
          !tipoDocumento.trim()
        ) {
          setError(
            "Selecciona el tipo " +
            "de documento.",
          );

          return null;
        }

        if (
          !numeroDocumento.trim()
        ) {
          setError(
            "Ingresa el número " +
            "de documento.",
          );

          return null;
        }
      }

      if (
        documentoPendiente &&
        !motivoPendiente.trim()
      ) {
        setError(
          "Indica el motivo por el cual " +
          "el documento est? pendiente.",
        );

        return null;
      }

      if (lineas.length === 0) {
        setError(
          "Agrega al menos un " +
          "producto.",
        );

        return null;
      }

      for (
        const linea of lineas
      ) {
        const cantidad = Number(
          linea.cantidad,
        );

        const costo = Number(
          linea.costo_unitario,
        );

        if (
          !Number.isFinite(cantidad) ||
          cantidad <= 0
        ) {
          setError(
            `La cantidad de ` +
            `${linea.producto.codigo} ` +
            `debe ser mayor a cero.`,
          );

          return null;
        }

        if (
          !Number.isFinite(costo) ||
          costo < 0
        ) {
          setError(
            `El costo de ` +
            `${linea.producto.codigo} ` +
            `no puede ser negativo.`,
          );

          return null;
        }
      }

      return {
        fecha,
        proveedor_id:
          Number(proveedorId),
        almacen_codigo:
          almacenCodigo,

        documento_pendiente:
          documentoPendiente,

        tipo_documento:
          documentoPendiente
            ? null
            : tipoDocumento.trim(),

        numero_documento:
          documentoPendiente
            ? null
            : numeroDocumento.trim(),

        motivo_factura_pendiente:
          documentoPendiente
            ? motivoPendiente.trim()
            : null,
        observacion:
          observacion.trim()
            ? observacion.trim()
            : null,
        detalles: lineas.map(
          (linea) => ({
            producto_id:
              linea.producto.id,
            cantidad:
              Number(
                linea.cantidad,
              ),
            costo_unitario:
              Number(
                linea.costo_unitario,
              ),
          }),
        ),
      };
    };


  const ejecutarSimulacion =
    async () => {
      const payload =
        construirPayload();

      if (!payload) {
        return;
      }

      setProcesando(true);
      setSimulacion(null);
      setCompraRegistrada(null);

      try {
        const resultado =
          await simularCompra(
            payload,
          );

        setSimulacion(
          resultado,
        );
      } catch (e) {
        setError(
          obtenerMensajeError(e),
        );
      } finally {
        setProcesando(false);
      }
    };


  const ejecutarRegistro =
    async () => {
      const payload =
        construirPayload();

      if (!payload) {
        return;
      }

      const confirmar =
        window.confirm(
          "¿Registrar esta compra? " +
          "Esta acción actualizará " +
          "el stock y generará los lotes.",
        );

      if (!confirmar) {
        return;
      }

      setProcesando(true);
      setError(null);

      try {
        const resultado =
          await registrarCompra(
            payload,
          );
        // INVENTARIO_FISICO_PENDIENTE
        if (!("movimiento_id" in resultado)) {
          window.alert(
            resultado.mensaje
            + "\n\nInventario: "
            + resultado.inventario_codigo,
          );

          nuevaCompra();
          return;
        }

        setCompraRegistrada(
          resultado,
        );

        setSimulacion(null);
      } catch (e) {
        setError(
          obtenerMensajeError(e),
        );
      } finally {
        setProcesando(false);
      }
    };


  const cargarHistorialCompras = async () => {
    setCargandoHistorial(true);

    try {
      const respuesta =
        await obtenerHistorialCompras();

      setHistorialCompras(
        respuesta.items,
      );

    } catch {
      setError(
        "No se pudo cargar el historial de compras."
      );

    } finally {
      setCargandoHistorial(false);
    }
  };



  const nuevaCompra = () => {
    setFecha(
      fechaLocalActual(),
    );

    setProveedorId("");

    if (
      almacenes.length > 0
    ) {
      setAlmacenCodigo(
        almacenes[0].codigo,
      );
    }

    setDocumentoPendiente(false);

    setTipoDocumento(
      "FACTURA",
    );

    setNumeroDocumento("");
    setMotivoPendiente("");
    setObservacion("");
    setLineas([]);
    setBusquedaProducto("");
    setSimulacion(null);
    setCompraRegistrada(null);
    setError(null);

    void buscarProductosCompra()
      .then(setProductos)
      .catch(() => undefined);
  };


  return (
    <div className="compras-page">

      <div className="compras-tabs">

        <button
          type="button"
          className={
            seccion === "registro"
              ? "active"
              : ""
          }
          onClick={() =>
            setSeccion("registro")
          }
        >
          Nueva compra
        </button>


        <button
          type="button"
          className={
            seccion === "historial"
              ? "active"
              : ""
          }
          onClick={() =>
            setSeccion("historial")
          }
        >
          Historial
        </button>


        <button
          type="button"
          className={
            seccion === "requerimientos"
              ? "active"
              : ""
          }
          onClick={() =>
            setSeccion("requerimientos")
          }
        >
          Requerimientos
        </button>



        <button
          type="button"
          className={
            seccion === "cotizaciones"
              ? "active"
              : ""
          }
          onClick={() =>
            setSeccion("cotizaciones")
          }
        >
          Cotizaciones
        </button>


        <button
          type="button"
          className={
            seccion === "ordenes"
              ? "active"
              : ""
          }
          onClick={() =>
            setSeccion("ordenes")
          }
        >
          Órdenes
        </button>


        <button
          type="button"
          className={
            seccion === "pagos"
              ? "active"
              : ""
          }
          onClick={() =>
            setSeccion("pagos")
          }
        >
          Pagos
        </button>

      </div>


      {seccion === "historial" && (
        <HistorialCompras
          items={historialCompras}
          cargando={cargandoHistorial}
        />
      )}


      {seccion === "requerimientos" && (
        <Requerimientos />
      )}



      {seccion === "cotizaciones" && (
        <Cotizaciones
          onCotizacionesCargadas={
            setCotizacionesDisponibles
          }
          onSeleccionarCotizacion={
            setCotizacionSeleccionadaOC
          }
        />
      )}


      {seccion === "ordenes" && (
        <OrdenesCompra
          cotizaciones={
            cotizacionSeleccionadaOC
              ? [cotizacionSeleccionadaOC]
              : cotizacionesDisponibles
          }
        />
      )}


      {seccion === "registro" && (
        <>

      <div className="compras-heading">
        <div>
          <div className="compras-eyebrow">
            ALMACÉN
          </div>

          <h1>Nueva compra</h1>

          <p>
            Registra el ingreso de productos,
            costos y nuevos lotes de inventario.
          </p>
        </div>

        <button
          className="compras-refresh"
          type="button"
          onClick={() =>
            void cargarCatalogos()
          }
          disabled={
            cargandoCatalogos
          }
        >
          <IconActualizar
            size={17}
            className={
              cargandoCatalogos
                ? "compras-spin"
                : ""
            }
          />
          Actualizar catálogos
        </button>
      </div>

      {error && (
        <div className="compras-alert error">
          <IconAdvertencia size={19} />
          <span>{error}</span>
        </div>
      )}

      <section className="compras-card">
        <div className="compras-section-title">
          <IconCompras size={19} />

          <div>
            <h2>Datos de compra</h2>
            <p>
              Información general del ingreso.
            </p>
          </div>
        </div>

        <div className="compras-form-grid">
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

          <div className="compras-wide compras-field">
            <div className="compras-field-heading">
              <span>Proveedor *</span>

              {puedeCrearMaestros && (
                <button
                  type="button"
                  className="compras-inline-create"
                  onClick={() =>
                    setMostrarNuevoProveedor(true)
                  }
                >
                  + Nuevo proveedor
                </button>
              )}
            </div>

            <select
              value={proveedorId}
              onChange={(event) => {
                setProveedorId(
                  event.target.value,
                );
                invalidarSimulacion();
              }}
              disabled={
                cargandoCatalogos
              }
            >
              <option value="">
                Seleccionar proveedor
              </option>

              {proveedores.map(
                (proveedor) => (
                  <option
                    key={proveedor.id}
                    value={proveedor.id}
                  >
                    {proveedor.razon_social}
                  </option>
                ),
              )}
            </select>
          </div>

          <label>
            <span>Almacén destino *</span>

            <select
              value={almacenCodigo}
              onChange={(event) => {
                setAlmacenCodigo(
                  event.target.value,
                );
                invalidarSimulacion();
              }}
              disabled={
                cargandoCatalogos
              }
            >
              <option value="">
                Seleccionar
              </option>

              {almacenes.map(
                (almacen) => (
                  <option
                    key={almacen.id}
                    value={almacen.codigo}
                  >
                    {almacen.codigo}
                    {" — "}
                    {almacen.nombre}
                  </option>
                ),
              )}
            </select>
          </label>

          <div className="compras-document-status compras-full">
            <span className="compras-field-label">
              Estado del documento *
            </span>

            <div className="compras-document-options">
              <label
                className={
                  "compras-document-option" +
                  (
                    !documentoPendiente
                      ? " active"
                      : ""
                  )
                }
              >
                <input
                  type="radio"
                  name="estado-documento"
                  checked={!documentoPendiente}
                  onChange={() => {
                    setDocumentoPendiente(false);

                    if (!tipoDocumento) {
                      setTipoDocumento("FACTURA");
                    }

                    setMotivoPendiente("");
                    invalidarSimulacion();
                  }}
                />

                <div>
                  <strong>
                    Documento disponible
                  </strong>

                  <small>
                    Ya tienes factura, boleta
                    u otro comprobante.
                  </small>
                </div>
              </label>

              <label
                className={
                  "compras-document-option" +
                  (
                    documentoPendiente
                      ? " active"
                      : ""
                  )
                }
              >
                <input
                  type="radio"
                  name="estado-documento"
                  checked={documentoPendiente}
                  onChange={() => {
                    setDocumentoPendiente(true);
                    setTipoDocumento("");
                    setNumeroDocumento("");
                    invalidarSimulacion();
                  }}
                />

                <div>
                  <strong>
                    Documento pendiente
                  </strong>

                  <small>
                    {"El proveedor entregará el comprobante después."}
                  </small>
                </div>
              </label>
            </div>
          </div>

          {!documentoPendiente && (
            <>
              <label>
                <span>Tipo documento *</span>

                <select
                  value={tipoDocumento}
                  onChange={(event) => {
                    setTipoDocumento(
                      event.target.value,
                    );
                    invalidarSimulacion();
                  }}
                >
                  <option value="FACTURA">
                    Factura
                  </option>

                  <option value="BOLETA">
                    Boleta
                  </option>

                  <option value="NOTA_DE_VENTA">
                    Nota de venta
                  </option>

                  <option value="OTRO">
                    Otro
                  </option>
                </select>
              </label>

              <label>
                <span>{"Número documento *"}</span>

                <input
                  type="text"
                  value={numeroDocumento}
                  onChange={(event) => {
                    setNumeroDocumento(
                      event.target.value,
                    );
                    invalidarSimulacion();
                  }}
                  placeholder="Ej. F001-000123"
                  maxLength={60}
                />
              </label>
            </>
          )}

          {documentoPendiente && (
            <label className="compras-wide">
              <span>
                Motivo del documento pendiente *
              </span>

              <input
                type="text"
                value={motivoPendiente}
                onChange={(event) => {
                  setMotivoPendiente(
                    event.target.value,
                  );
                  invalidarSimulacion();
                }}
                placeholder={
                  "Ej. El proveedor enviará " +
                  "la factura mañana"
                }
              />
            </label>
          )}

          <label className="compras-full">
            <span>Observación</span>

            <textarea
              value={observacion}
              onChange={(event) => {
                setObservacion(
                  event.target.value,
                );
                invalidarSimulacion();
              }}
              rows={3}
              placeholder="Observación opcional"
            />
          </label>
        </div>
      </section>

      <section className="compras-card">
        <div className="compras-section-title">
          <IconProductoAgregar size={19} />

          <div>
            <h2>Productos</h2>
            <p>
              Agrega los productos incluidos
              en el documento de compra.
            </p>
          </div>
        </div>

        <div className="compras-product-search">
          <IconBuscar size={18} />

          <input
            type="search"
            value={busquedaProducto}
            onChange={(event) =>
              setBusquedaProducto(
                event.target.value,
              )
            }
            placeholder={
              "Buscar por código, " +
              "descripción o marca"
            }
          />

          {buscandoProductos && (
            <span className="compras-search-status">
              Buscando...
            </span>
          )}

          {puedeCrearMaestros && (
            <button
              type="button"
              className="compras-secondary-action"
              onClick={() =>
                setMostrarNuevoProducto(true)
              }
            >
              + Nuevo producto
            </button>
          )}
        </div>

        <div className="compras-product-results">
          {productos.length === 0 ? (
            <div className="compras-empty-small">
              No se encontraron productos.
            </div>
          ) : (
            productos.map(
              (producto) => {
                const agregado =
                  lineas.some(
                    (linea) =>
                      linea.producto.id ===
                      producto.id,
                  );

                return (
                  <button
                    key={producto.id}
                    type="button"
                    className={
                      "compras-product-option" +
                      (
                        agregado
                          ? " selected"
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
                        {producto.descripcion}
                      </span>

                      <small>
                        {producto.marca ||
                          "Sin marca"}
                        {" · "}
                        {producto.unidad}
                      </small>
                    </div>

                    <IconAgregar size={18} />
                  </button>
                );
              },
            )
          )}
        </div>

        <div className="compras-lines-wrap">
          <table className="compras-lines">
            <thead>
              <tr>
                <th>Producto</th>
                <th>Unidad</th>
                <th>Cantidad</th>
                <th>Costo unit.</th>
                <th>Subtotal</th>
                <th></th>
              </tr>
            </thead>

            <tbody>
              {lineas.length === 0 ? (
                <tr>
                  <td
                    colSpan={6}
                    className="compras-empty"
                  >
                    Aún no has agregado productos.
                  </td>
                </tr>
              ) : (
                lineas.map(
                  (linea) => {
                    const subtotal =
                      Number(
                        linea.cantidad,
                      ) *
                      Number(
                        linea.costo_unitario,
                      );

                    return (
                      <tr
                        key={
                          linea.producto.id
                        }
                      >
                        <td>
                          <strong>
                            {
                              linea
                                .producto
                                .codigo
                            }
                          </strong>

                          <span>
                            {
                              linea
                                .producto
                                .descripcion
                            }
                          </span>
                        </td>

                        <td>
                          {
                            linea
                              .producto
                              .unidad
                          }
                        </td>

                        <td>
                          <input
                            type="text"
                            inputMode={
                              esUnidadEntera(
                                linea.producto.unidad,
                              )
                                ? "numeric"
                                : "decimal"
                            }
                            value={
                              linea.cantidad
                            }
                            onChange={(
                              event,
                            ) =>
                              actualizarLinea(
                                linea
                                  .producto
                                  .id,
                                "cantidad",
                                sanitizarCantidad(
                              event.target.value,
                              linea.producto.unidad,
                            ),
                              )
                            }
                          />
                        </td>

                        <td>
                          <div className="compras-money-input">
                            <span>S/</span>

                            <input
                              type="number"
                              min="0"
                              step="0.000001"
                              value={
                                linea
                                  .costo_unitario
                              }
                              onChange={(
                                event,
                              ) =>
                                actualizarLinea(
                                  linea
                                    .producto
                                    .id,
                                  "costo_unitario",
                                  event
                                    .target
                                    .value,
                                )
                              }
                            />
                          </div>
                        </td>

                        <td className="compras-subtotal">
                          {dinero(
                            Number.isFinite(
                              subtotal,
                            )
                              ? subtotal
                              : 0,
                          )}
                        </td>

                        <td>
                          <button
                            className="compras-delete"
                            type="button"
                            title="Eliminar producto"
                            onClick={() =>
                              eliminarLinea(
                                linea
                                  .producto
                                  .id,
                              )
                            }
                          >
                            <IconEliminar
                              size={17}
                            />
                          </button>
                        </td>
                      </tr>
                    );
                  },
                )
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="compras-summary">
        <div className="compras-summary-card">
                  <div className="compras-summary-icon product">
                    <IconProducto size={20} />
                  </div>

                  <div className="compras-summary-content">
                    <span>Productos</span>
                    <strong>
            {lineas.length}
          </strong>
                  </div>
                </div>

        <div className="compras-summary-card">
                  <div className="compras-summary-icon quantity">
                    <IconCantidad size={20} />
                  </div>

                  <div className="compras-summary-content">
                    <span>Cantidad total</span>
                    <strong>
            {numero(cantidadTotal)}
          </strong>
                  </div>
                </div>

        <div className="compras-summary-card">
                  <div className="compras-summary-icon cost">
                    <IconCosto size={20} />
                  </div>

                  <div className="compras-summary-content">
                    <span>Total compra</span>
                    <strong>
            {dinero(totalCompra)}
          </strong>
                  </div>
                </div>
      </section>

      {simulacion && (
        <section className="compras-simulation">
          <div className="compras-section-title">
            <IconSimular size={20} />

            <div>
              <h2>
                Simulación correcta
              </h2>

              <p>
                No se ha modificado el
                inventario todavía.
              </p>
            </div>
          </div>

          <div className="compras-simulation-summary">
            <span>
              {
                simulacion
                  .total_productos
              }{" "}
              productos
            </span>

            <span>
              {numero(
                simulacion
                  .cantidad_total,
              )}{" "}
              unidades
            </span>

            <strong>
              {dinero(
                simulacion.costo_total,
              )}
            </strong>
          </div>

          <div className="compras-sim-lines">
            {simulacion.detalles.map(
              (detalle) => (
                <div
                  key={
                    detalle.producto_id
                  }
                >
                  <span>
                    {detalle.codigo}
                  </span>

                  <span>
                    Stock:{" "}
                    {numero(
                      detalle
                        .stock_anterior,
                    )}
                    {" → "}
                    {numero(
                      detalle
                        .stock_nuevo,
                    )}
                  </span>

                  <strong>
                    {dinero(
                      detalle.costo_total,
                    )}
                  </strong>
                </div>
              ),
            )}
          </div>
        </section>
      )}

      <div className="compras-actions">
        <button
          type="button"
          className="compras-simulate"
          onClick={() =>
            void ejecutarSimulacion()
          }
          disabled={
            procesando ||
            compraRegistrada !== null
          }
        >
          <IconSimular size={18} />

          {procesando
            ? "Procesando..."
            : "Simular compra"}
        </button>

        <button
          type="button"
          className="compras-submit"
          onClick={() =>
            void ejecutarRegistro()
          }
          disabled={
            procesando ||
            compraRegistrada !== null
          }
        >
          <IconCompras size={18} />

          {procesando
            ? "Procesando..."
            : "Registrar compra"}
        </button>
      </div>

      {compraRegistrada && (
        <div className="compras-alert success">
          <IconExito size={20} />

          <div>
            <strong>
              Compra registrada correctamente
            </strong>

            <span>
              Movimiento #
              {compraRegistrada.movimiento_id}
              {" · "}
              {compraRegistrada.numero_documento ||
                "Documento pendiente"}
              {" · "}
              {dinero(
                compraRegistrada.costo_total,
              )}

      {compraRegistrada && (
        <CompraDocumentosPanel
          compra={compraRegistrada}
        />
      )}
            </span>
          </div>

          <button
            type="button"
            onClick={nuevaCompra}
          >
            Nueva compra
          </button>
        </div>
      )}


        </>
      )}


      {puedeCrearMaestros && (
        <>
          <NuevoProveedorModal
            abierto={mostrarNuevoProveedor}
            onCerrar={() =>
              setMostrarNuevoProveedor(false)
            }
            onCreado={(proveedor) => {
              setProveedores((actuales) =>
                [
                  ...actuales.filter(
                    (item) =>
                      item.id !== proveedor.id,
                  ),
                  proveedor,
                ].sort((a, b) =>
                  a.razon_social.localeCompare(
                    b.razon_social,
                    "es",
                  ),
                ),
              );

              setProveedorId(
                String(proveedor.id),
              );

              invalidarSimulacion();
            }}
          />

          <NuevoProductoModal
            abierto={mostrarNuevoProducto}
            unidades={unidades}
            onCerrar={() =>
              setMostrarNuevoProducto(false)
            }
            onCreado={(producto) => {
              setProductos((actuales) =>
                [
                  ...actuales.filter(
                    (item) =>
                      item.id !== producto.id,
                  ),
                  producto,
                ].sort((a, b) =>
                  a.codigo.localeCompare(
                    b.codigo,
                    "es",
                    {
                      numeric: true,
                    },
                  ),
                ),
              );

              setBusquedaProducto(
                producto.codigo,
              );

              agregarProducto(producto);
            }}
          />
        </>
      )}

    </div>
  );
}
