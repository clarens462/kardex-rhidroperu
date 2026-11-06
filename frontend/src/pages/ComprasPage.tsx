import { ErpPagination } from '../components/erp/ErpDataTable';
import { EvidenciasOperaciones } from '../components/AdjuntosOperativos';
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
  IconCompras,
  IconEliminar,
  IconExito,
  IconProductoAgregar,
} from "../ui/iconBank";
import {
  useEffect,
  useCallback,
  useRef,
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
  consultarProductosCompra,
  obtenerAlmacenesCompra,
  obtenerProveedoresCompra,
  obtenerUnidadesCompra,
  registrarCompra,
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
import { useSearchParams } from "react-router-dom";
import { ErpConfirmationDialog, ErpPageHeader, ErpState } from "../components/erp/ErpFeedback";
import type { OperacionPendienteInventarioRespuesta } from "../types/inventarioFisico";
import { ErpField, ErpFormSection } from "../components/erp/ErpForm";
import { CompraCombobox } from "../components/compras/CompraCombobox";
import type { CompraHistorialFiltros, CompraHistorialListado } from "../types/compra";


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
  const [revision, setRevision] = useState<CompraCrear | null>(null);
  const revisarRef = useRef<HTMLButtonElement>(null);
  const registroFormRef = useRef<HTMLFieldSetElement>(null);
  const operacionEnCurso=useRef(false);
  const errorCompraRef=useRef<HTMLDivElement>(null);
  const [compraPendiente,setCompraPendiente]=useState<OperacionPendienteInventarioRespuesta|null>(null);

  const [sectionParams, setSectionParams] = useSearchParams();
  const [paginaProductos, setPaginaProductos] = useState(1), [totalProductos, setTotalProductos] = useState(0);
  const validSections = ['registro', 'historial', 'requerimientos', 'cotizaciones', 'ordenes'];
  const seccion = validSections.includes(sectionParams.get('seccion') ?? '') ? sectionParams.get('seccion')! : 'registro';
  const setSeccion = (value: string) => { const next = new URLSearchParams(sectionParams); next.set('seccion', value); setSectionParams(next); };
  const [busquedaProveedor, setBusquedaProveedor] = useState('');
  const [validarCampos, setValidarCampos] = useState(false);
  const [historialFiltros, setHistorialFiltros] = useState<CompraHistorialFiltros>({});
  const [historialPagina, setHistorialPagina] = useState(1);
  const [historialResumen, setHistorialResumen] = useState<CompraHistorialListado | null>(null);
  const [historialError, setHistorialError] = useState<string | null>(null);
  const historialRequest = useRef(0);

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

  useEffect(()=>{if(error && !revision) errorCompraRef.current?.focus();},[error, revision]);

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


  const catalogosRequest=useRef(0);
  const cargarCatalogos=useCallback(async(signal?:AbortSignal)=>{
    const seq=++catalogosRequest.current;
    setCargandoCatalogos(true);
    try{
      const [listaProveedores,listaAlmacenes,listaUnidades]=await Promise.all([obtenerProveedoresCompra(),obtenerAlmacenesCompra(),obtenerUnidadesCompra()]);
      if(seq!==catalogosRequest.current||signal?.aborted)return;
      setProveedores(listaProveedores);setAlmacenes(listaAlmacenes);setUnidades(listaUnidades);
      setAlmacenCodigo(actual=>actual||listaAlmacenes[0]?.codigo||'');setError(null);
    }catch(e){if(seq===catalogosRequest.current&&!signal?.aborted)setError(obtenerMensajeError(e));}
    finally{if(seq===catalogosRequest.current&&!signal?.aborted)setCargandoCatalogos(false);}
  },[]);
  useEffect(()=>{const controller=new AbortController();void cargarCatalogos(controller.signal);return()=>controller.abort();},[cargarCatalogos]);

  const cargarHistorialCompras = useCallback(async () => {
    const request = ++historialRequest.current;
    setCargandoHistorial(true); setHistorialError(null);
    try {
      const respuesta = await obtenerHistorialCompras(historialPagina, 25, historialFiltros);
      if (request === historialRequest.current) { setHistorialCompras(respuesta.items); setHistorialResumen(respuesta); }
    } catch (failure) {
      if (request === historialRequest.current) setHistorialError(obtenerMensajeError(failure));
    } finally { if (request === historialRequest.current) setCargandoHistorial(false); }
  }, [historialPagina, historialFiltros]);

  useEffect(() => {
    if (seccion !== "historial") {
      return;
    }

    void cargarHistorialCompras();

  }, [seccion, cargarHistorialCompras]);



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
              await consultarProductosCompra(
                busquedaProducto.trim(), paginaProductos,
              );

            if (!cancelado) {
              setProductos(resultado.items); setTotalProductos(resultado.total);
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
  }, [busquedaProducto, paginaProductos]);


  const actualizarBorrador =
    () => {
      setCompraRegistrada(null);
      setError(null);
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
    actualizarBorrador();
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

    actualizarBorrador();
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

    actualizarBorrador();
  };


  const construirPayload =
    (): CompraCrear | null => {
      setError(null);
      setValidarCampos(true);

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
          "el documento está pendiente.",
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
          !linea.costo_unitario.trim() ||
          !Number.isFinite(costo) ||
          costo < 0
        ) {
          setError(
            `El costo de ` +
            `${linea.producto.codigo} ` +
            `debe indicarse y no puede ser negativo.`,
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


  const revisarCompra = () => {
    if (operacionEnCurso.current || compraRegistrada || compraPendiente) return;
    setValidarCampos(true);
    const payload = construirPayload();
    const invalid = registroFormRef.current?.querySelector<HTMLInputElement>('input:invalid, select:invalid, textarea:invalid');
    if (payload && invalid) { setError(invalid.validationMessage); invalid.focus(); return; }
    if (!payload) { requestAnimationFrame(() => errorCompraRef.current?.focus()); return; }
    setRevision(payload);
  };

  const ejecutarRegistro = async () => {
    if (!revision || operacionEnCurso.current || compraRegistrada || compraPendiente) return;
    operacionEnCurso.current = true;
    setProcesando(true); setError(null);
    try {
      const resultado = await registrarCompra(revision);
      if (!("movimiento_id" in resultado)) setCompraPendiente(resultado);
      else setCompraRegistrada(resultado);
      setRevision(null);
      requestAnimationFrame(() => document.querySelector<HTMLElement>('.compras-result')?.focus());
    } catch (e) {
      setError(obtenerMensajeError(e));
    } finally {
      operacionEnCurso.current = false; setProcesando(false);
    }
  };

  const nuevaCompra = () => {
      setValidarCampos(false); setBusquedaProveedor('');
    if(operacionEnCurso.current)return;
    setCompraPendiente(null);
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
    setCompraRegistrada(null);
    setError(null);

    setPaginaProductos(1);
  };


  return (
    <div className={"compras-page" + (seccion === "registro" ? " compras-registro" : "")}>
      <ErpPageHeader title={seccion === "registro" ? "Nueva compra" : "Compras"} module="Almacén" description={seccion === "registro" ? "Registra productos, costos y documentos del ingreso." : "Registro, solicitudes, cotizaciones y seguimiento de tus compras."} actions={<EvidenciasOperaciones entidad="compras" />} />
      <nav className="compras-tabs" aria-label="Secciones de compras">

        <button
          type="button"
          className={
            seccion === "registro"
              ? "active"
              : ""
          }
          aria-current={seccion === "registro" ? 'page' : undefined}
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
          aria-current={seccion === "historial" ? 'page' : undefined}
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
          aria-current={seccion === "requerimientos" ? 'page' : undefined}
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
          aria-current={seccion === "cotizaciones" ? 'page' : undefined}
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
          aria-current={seccion === "ordenes" ? 'page' : undefined}
          onClick={() =>
            setSeccion("ordenes")
          }
        >
          Órdenes
        </button>

      </nav>
      {seccion === "historial" && (
        <HistorialCompras
          filtros={historialFiltros}
          onFiltros={filtros => { setHistorialFiltros(filtros); setHistorialPagina(1); }}
          items={historialCompras}
          cargando={cargandoHistorial}
          resumen={historialResumen}
          pagina={historialPagina}
          onPagina={setHistorialPagina}
          error={historialError}
          onActualizar={() => void cargarHistorialCompras()}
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
          onIrA={setSeccion}
        />
      )}


      {seccion === "registro" && (
        <>
      <fieldset ref={registroFormRef} className="compras-registro-fields" disabled={procesando || revision !== null || cargandoCatalogos || compraRegistrada !== null || compraPendiente !== null} aria-busy={procesando || cargandoCatalogos}>
        <legend>Registro de compra</legend>
        <div className="compras-heading">
          <p>Completa los campos obligatorios (*) y revisa los ítems antes de confirmar.</p>
          <button className="erp-button compras-catalog-refresh" type="button" disabled={cargandoCatalogos} onClick={() => void cargarCatalogos()}><IconActualizar size={17} className={cargandoCatalogos ? 'compras-spin' : ''} />{cargandoCatalogos ? 'Cargando catálogos…' : 'Actualizar catálogos'}</button>
        </div>
        {error && <div ref={errorCompraRef} tabIndex={-1} role="alert" className="compras-alert error"><IconAdvertencia size={19}/><span>{error}</span></div>}
        {cargandoCatalogos && <ErpState kind="loading" title="Cargando catálogos de compra…" />}
        <div className="compras-workspace">
          <div className="compras-entry">
            <ErpFormSection title="1. Datos generales" description="Fecha de operación y destino del ingreso.">
              <div className="compras-fields">
                <ErpField label="Fecha" required error={validarCampos && !fecha ? 'Selecciona la fecha de compra.' : undefined}><input type="date" value={fecha} onChange={e => { setFecha(e.target.value); actualizarBorrador(); }} /></ErpField>
                <ErpField label="Almacén destino" required error={validarCampos && !almacenCodigo ? 'Selecciona un almacén.' : undefined}><select value={almacenCodigo} onChange={e => { setAlmacenCodigo(e.target.value); actualizarBorrador(); }}><option value="">Seleccionar almacén</option>{almacenes.map(a => <option key={a.id} value={a.codigo}>{a.codigo} — {a.nombre}</option>)}</select></ErpField>
              </div>
            </ErpFormSection>
            <ErpFormSection title="2. Proveedor y documento" description="Selecciona el proveedor y el comprobante que respalda la compra.">
              <div className="compras-supplier">
                <CompraCombobox label="Proveedor *" value={busquedaProveedor} placeholder="Buscar por razón social"
                  error={validarCampos && !proveedorId ? 'Selecciona un proveedor de la lista.' : undefined}
                  onChange={value => { setBusquedaProveedor(value); setProveedorId(''); actualizarBorrador(); }}
                  options={proveedores.filter(p => p.razon_social.toLocaleLowerCase('es').includes(busquedaProveedor.trim().toLocaleLowerCase('es'))).map(p => ({ id: p.id, label: p.razon_social }))}
                  onSelect={id => { setProveedorId(String(id)); setBusquedaProveedor(proveedores.find(p => p.id === id)?.razon_social || ''); actualizarBorrador(); }} />
                {puedeCrearMaestros && <button type="button" className="erp-button" onClick={() => setMostrarNuevoProveedor(true)}><IconAgregar size={16}/>Nuevo proveedor</button>}
              </div>
              <div className="compras-document-options" role="group" aria-label="Estado del documento">
                <label className={'compras-document-option' + (!documentoPendiente ? ' active' : '')}><input type="radio" name="estado-documento" checked={!documentoPendiente} onChange={() => { setDocumentoPendiente(false); setMotivoPendiente(''); actualizarBorrador(); }}/><span><strong>Documento disponible</strong><small>Factura, boleta u otro comprobante.</small></span></label>
                <label className={'compras-document-option' + (documentoPendiente ? ' active' : '')}><input type="radio" name="estado-documento" checked={documentoPendiente} onChange={() => { setDocumentoPendiente(true); actualizarBorrador(); }}/><span><strong>Documento pendiente</strong><small>Registra el motivo para su seguimiento.</small></span></label>
              </div>
              <div className="compras-fields">
                {!documentoPendiente ? <>
                  <ErpField label="Tipo de documento" required><select value={tipoDocumento} onChange={e => { setTipoDocumento(e.target.value); actualizarBorrador(); }}><option value="FACTURA">Factura</option><option value="BOLETA">Boleta</option><option value="NOTA_DE_VENTA">Nota de venta</option><option value="OTRO">Otro</option></select></ErpField>
                  <ErpField label="Número documento" required error={validarCampos && !numeroDocumento.trim() ? 'Ingresa el número de documento.' : undefined}><input value={numeroDocumento} maxLength={60} placeholder="Ej. F001-000123" onChange={e => { setNumeroDocumento(e.target.value); actualizarBorrador(); }}/></ErpField>
                </> : <ErpField label="Motivo del documento pendiente" required error={validarCampos && !motivoPendiente.trim() ? 'Indica el motivo del documento pendiente.' : undefined}><input value={motivoPendiente} onChange={e => { setMotivoPendiente(e.target.value); actualizarBorrador(); }}/></ErpField>}
                <ErpField className="compras-full" label="Observación" hint="Opcional."><textarea rows={2} value={observacion} onChange={e => { setObservacion(e.target.value); actualizarBorrador(); }}/></ErpField>
              </div>
            </ErpFormSection>
            <section className="compras-card">
              <div className="compras-section-title"><IconProductoAgregar size={20}/><div><h2>3. Ítems de compra</h2><p>Busca productos y edita cantidades y costos unitarios en la tabla.</p></div></div>
              <div className="compras-product-picker">
                <CompraCombobox label="Buscar productos" value={busquedaProducto} placeholder="Código, descripción o marca" requireQuery
                  pagination={<ErpPagination page={paginaProductos} pages={Math.ceil(totalProductos / 50)} total={totalProductos} disabled={buscandoProductos} onChange={p => { setPaginaProductos(p); setBuscandoProductos(true); }} />}
                  onChange={value => { setPaginaProductos(1); setBusquedaProducto(value); setBuscandoProductos(true); }} loading={buscandoProductos}
                  options={productos.map(p => ({ id: p.id, label: `${p.codigo} · ${p.descripcion}`, detail: `${p.marca || 'Sin marca'} · ${p.unidad}`, disabled: lineas.some(l => l.producto.id === p.id) }))}
                  onSelect={id => { const p = productos.find(p => p.id === id); if (p) { agregarProducto(p); setBusquedaProducto(''); } }} />
                {puedeCrearMaestros && <button type="button" className="erp-button" onClick={() => setMostrarNuevoProducto(true)}><IconAgregar size={16}/>Nuevo producto</button>}
              </div>
        <div className="compras-lines-wrap" role="region" aria-label="Ítems de la compra" tabIndex={0}>
          <table className="compras-lines"><caption className="sr-only">Detalle editable de la compra</caption>
            <thead>
              <tr>
                <th scope="col">Producto</th>
                <th scope="col">Unidad</th>
                <th scope="col">Cantidad</th>
                <th scope="col">Costo unitario PEN</th>
                <th scope="col">Subtotal</th>
                <th scope="col">Eliminar</th>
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
                            aria-label={`Cantidad de ${linea.producto.codigo} en ${linea.producto.unidad}`}
                            required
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
                              aria-label={`Costo unitario de ${linea.producto.codigo}`}
                              required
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
                            aria-label={`Eliminar ${linea.producto.codigo}`} title="Eliminar producto"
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

              {validarCampos && !lineas.length && <p className="compras-inline-error">Agrega al menos un producto para continuar.</p>}
              {validarCampos && lineas.filter(l => !l.cantidad.trim() || !Number.isFinite(Number(l.cantidad)) || Number(l.cantidad) <= 0 || !l.costo_unitario.trim() || !Number.isFinite(Number(l.costo_unitario)) || Number(l.costo_unitario) < 0).map(l => <p key={l.producto.id} className="compras-inline-error">{l.producto.codigo}: indica una cantidad mayor a cero y un costo no negativo.</p>)}
            </section>
          </div>
        </div>
      </fieldset>
      {!compraRegistrada && !compraPendiente && <div className="compras-bottom-bar" aria-label="Totales y revisión de compra">
        <dl><div><dt>Productos</dt><dd>{lineas.length}</dd></div><div><dt>Cantidad total</dt><dd>{numero(cantidadTotal)} <small>(unidades de cada ítem)</small></dd></div><div className="compras-bar-total"><dt>Total PEN</dt><dd>{dinero(totalCompra)}</dd></div></dl>
        <button ref={revisarRef} type="button" className="erp-button erp-button-primary" disabled={procesando || cargandoCatalogos || revision !== null} onClick={revisarCompra}><IconCompras size={18}/>Revisar compra</button>
      </div>}
      <ErpConfirmationDialog open={revision !== null} title="Revisar compra" destructive={false} busy={procesando}
        cancelLabel="Volver a editar" confirmLabel="Confirmar registro"
        onCancel={() => { if (!operacionEnCurso.current) { setRevision(null); setError(null); requestAnimationFrame(() => revisarRef.current?.focus()); } }}
        onConfirm={() => void ejecutarRegistro()}>
        {revision && <div className="compras-modal-review">
          <dl className="compras-review-data">
            <div><dt>Fecha</dt><dd>{revision.fecha}</dd></div>
            <div><dt>Proveedor</dt><dd>{proveedores.find(p => p.id === revision.proveedor_id)?.razon_social}</dd></div>
            <div><dt>Almacén destino</dt><dd>{almacenes.find(a => a.codigo === revision.almacen_codigo)?.nombre} · {revision.almacen_codigo}</dd></div>
            <div><dt>Estado del documento</dt><dd>{revision.documento_pendiente ? 'Documento pendiente' : 'Documento disponible'}</dd></div>
            {!revision.documento_pendiente ? <><div><dt>Tipo de documento</dt><dd>{revision.tipo_documento}</dd></div><div><dt>Número documento</dt><dd>{revision.numero_documento}</dd></div></> : <div><dt>Motivo pendiente</dt><dd>{revision.motivo_factura_pendiente}</dd></div>}
            <div><dt>Observación</dt><dd>{revision.observacion || 'Sin observaciones'}</dd></div>
          </dl>
          <div className="compras-lines-wrap" role="region" aria-label="Productos por confirmar" tabIndex={0}>
            <table className="compras-lines"><caption>Productos por confirmar</caption><thead><tr><th scope="col">Producto</th><th scope="col">Unidad</th><th scope="col">Cantidad</th><th scope="col">Costo unitario PEN</th><th scope="col">Subtotal PEN</th></tr></thead>
              <tbody>{lineas.map(l => <tr key={l.producto.id}><td><strong>{l.producto.codigo}</strong><span>{l.producto.descripcion}</span></td><td>{l.producto.unidad}</td><td>{numero(l.cantidad)}</td><td>{l.costo_unitario}</td><td>{dinero(Number(l.cantidad) * Number(l.costo_unitario))}</td></tr>)}</tbody>
            </table>
          </div>
          <p className="compras-modal-total">{lineas.length} productos · Total compra <strong>{dinero(totalCompra)}</strong></p>
          <p>Al confirmar se registrará el ingreso. Si hay un inventario físico abierto, la compra quedará pendiente y no se modificará el stock.</p>
          {error && <div role="alert" className="compras-alert error">{error}</div>}
          {procesando && <p role="status">Registrando compra…</p>}
        </div>}
      </ErpConfirmationDialog>
      {compraPendiente&&<section className="erp-card compras-pendiente compras-result" tabIndex={-1} role="status"><h2>Compra pendiente de inventario físico</h2><p>{compraPendiente.mensaje}</p><p>Operación #{compraPendiente.id} · {compraPendiente.inventario_codigo} · Estado {compraPendiente.estado}</p><p>No se modificó el stock ni se crearon lotes nuevos. Conserva esta referencia para su seguimiento.</p><button type="button" className="erp-button" onClick={nuevaCompra}>Registrar otra compra</button></section>}
      {compraRegistrada && (
        <div className="compras-alert success compras-result" role="status" tabIndex={-1}>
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

            </span>
          </div>

          <button
            type="button"
            onClick={nuevaCompra}
          >
            Registrar otra compra
          </button>
        </div>
      )}
      {compraRegistrada&&<CompraDocumentosPanel compra={compraRegistrada}/>}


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

              setProveedorId(String(proveedor.id));
              setBusquedaProveedor(proveedor.razon_social);

              actualizarBorrador();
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

              setPaginaProductos(1); setBusquedaProducto(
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
