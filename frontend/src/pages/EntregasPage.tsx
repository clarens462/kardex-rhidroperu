import { almacenesOperativos } from '../api/almacenes';
import { EvidenciasOperaciones } from '../components/AdjuntosOperativos';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import {
  esUnidadEntera,
  sanitizarCantidad,
} from "../utils/cantidades";

import { IconCerrar } from "../ui/iconBank";

import {
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";


import {
  anularEntrega,
  buscarStockEntrega,
  registrarEntrega,
  listarGreExternasParaSalida,
  simularEntrega,
} from "../api/entregas";
import type { GreExternaParaSalida } from "../api/entregas";
import { GreExternaSalida } from "../components/GreExternaSalida";
import { useModulosOrganizacion } from "../hooks/useModulosOrganizacion";

import {
  listarProyectos,
} from "../api/proyectos";

import type {
  EntregaAnulacionRespuesta,
  EntregaCrear,
  EntregaRespuesta,
  EntregaStockItem,
} from "../types/entrega";

import type {
  Proyecto,
} from "../types/proyecto";
import { CompraCombobox } from "../components/compras/CompraCombobox";
import "./EntregasPage.css";
import { ErpDataTable } from '../components/erp/ErpDataTable';
import { useErpConfirmation } from '../components/erp/useErpConfirmation';
import { GreEntregaSection } from '../components/GreEntregaSection';
import type { EstadoGreEntrega } from '../components/GreEntregaSection';
import { KxTopBar } from '../components/v2/KxShell';
import { useAuth } from '../auth/AuthContext';
import { cancelarGuia } from '../api/gre';
import type { GuiaGre } from '../api/gre';
import { AVISO_ENSAYO, capacidadGreSimulada, obtenerGreSimulada } from '../api/greSimulada';
import type { CapacidadGreSimulada, GreSimulada } from '../api/greSimulada';
import { GreSimuladaPanel } from '../components/GreSimuladaPanel';
import '../components/GreSimuladaPanel.css';

const nuevaClaveOperacion = () => globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}-entrega`;
const EXCEPCIONES: [string, string][] = [['SIN_TRASLADO_EXTERNO', 'Sin traslado externo'], ['RECOJO_POR_DESTINATARIO', 'Recojo por el destinatario'], ['OTRA_AUTORIZADA', 'Otra excepción autorizada']];


interface LineaEntrega {
  producto: EntregaStockItem;
  cantidad: string;
}


type EntregaRegistradaDetalle = EntregaRespuesta['detalles'][number];
interface FilaEntrega {
  id: number; codigo: string; descripcion: string; unidad: string; disponible: number; cantidad: string; queda: number; error: 'exceso' | 'invalida' | null;
}

// Mismas condiciones que construirMateriales: la marca en la fila no sustituye esa validación.
function errorDeLinea(linea: LineaEntrega): 'exceso' | 'invalida' | null {
  const cantidad = Number(linea.cantidad);
  if (!Number.isFinite(cantidad) || cantidad <= 0) return 'invalida';
  return cantidad > Number(linea.producto.disponible) ? 'exceso' : null;
}

const desplazamiento = (): ScrollBehavior => window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';

function fechaCorta(valor: string): string {
  const [year, month, day] = valor.slice(0, 10).split('-');
  return day ? `${day}/${month}/${year}` : valor;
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
  const [almacenPrincipal, setAlmacenPrincipal] = useState('');
  useEffect(() => { void almacenesOperativos().then(o => setAlmacenPrincipal(o.PRINCIPAL?.codigo ?? '')).catch(() => setAlmacenPrincipal('')); }, []);
  const [greActiva, setGreActiva] = useState(false);
  const modulosContratados = useModulosOrganizacion();
  const [parametros, setParametros] = useSearchParams();
  const [greExternas, setGreExternas] = useState<GreExternaParaSalida[]>([]);
  const [greExterna, setGreExterna] = useState<GreExternaParaSalida | null>(null);
  // UAT-004: el servidor dice si esta instancia de ensayo admite el simulador; sin esa respuesta no se muestra nada.
  const [capSim, setCapSim] = useState<CapacidadGreSimulada>({ habilitado: false, puede_emitir: false, puede_aprobar: false });
  const [greSimulada, setGreSimuladaEstado] = useState<GreSimulada | null>(null);
  const guiaDeEntrega = useRef<number | null>(null);
  const [entregaVersion, setEntregaVersion] = useState(0);
  const prepararGuia = useRef<(() => Promise<GuiaGre | null>) | null>(null);
  const [greEstado, setGreEstado] = useState<EstadoGreEntrega>({ faltantes: [], conEntrega: true });
  const accionPieGre = useRef<(() => void) | null>(null);
  const exitoRef = useRef<HTMLDivElement>(null);
  const { usuario, cerrarSesion } = useAuth();
  const navigate = useNavigate();
  const [intentado, setIntentado] = useState(false);
  // Identifica esta salida: se conserva al reintentar y cambia si cambian los datos o empieza otra entrega.
  const claveOperacion = useRef(nuevaClaveOperacion());
  const [excepcionCodigo, setExcepcionCodigo] = useState('');
  const [excepcionMotivo, setExcepcionMotivo] = useState('');
  const [yaRegistrada, setYaRegistrada] = useState(false);
  const [movil] = useState(() => window.matchMedia('(max-width: 768px)').matches);
  const [simulando, setSimulando] = useState(false);
  const [errorSimulacion, setErrorSimulacion] = useState<string | null>(null);
  const [sinPermiso, setSinPermiso] = useState(false);
  const [greCancelada, setGreCancelada] = useState(false);
  const [fallaSalida, setFallaSalida] = useState<{ conGuia: boolean; sinRespuesta: boolean } | null>(null);
  const { request: confirmarOperacion, dialog: dialogoOperacion } = useErpConfirmation();
  const envioEnCurso = useRef(false);
  const errorRef = useRef<HTMLDivElement>(null);
  const [aviso, setAviso] = useState('');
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
  ] = useState(true);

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


  useEffect(() => { if (entregaRegistrada) exitoRef.current?.focus(); }, [entregaRegistrada]);

  const invalidarSimulacion = () => {
    // Una entrega registrada no se reabre al editar el formulario: la siguiente empieza con «Nueva entrega».
    if (entregaRegistrada && !entregaAnulada) return;
    claveOperacion.current = nuevaClaveOperacion();
    setFallaSalida(null);
    setErrorSimulacion(null);
    setSimulacion(null);
    setEntregaRegistrada(null);
    setEntregaAnulada(null);
    setMostrarAnulacion(false);
    setMotivoAnulacion("");
  };


  const cargarInicial = async () => {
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
      setError(null);

      setProductos(
        stock.items,
      );

    } catch (e) {
      if (axios.isAxiosError(e) && e.response?.status === 403) setSinPermiso(true);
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
  // GRE integrada y GRE emitida en SUNAT se excluyen: solo se consulta si la organización no tiene la integrada.
  const sinGreIntegrada = modulosContratados?.gre === false;
  const cargarGreExternas = () => listarGreExternasParaSalida().then(lista => { setGreExternas(lista); return lista; }).catch(() => { setGreExternas([]); return []; });
  const elegirGreExterna = async (gre: GreExternaParaSalida) => {
    const proyecto = proyectos.find(item => item.id === gre.proyecto_id);
    if (!proyecto) { setError(`No tienes acceso al proyecto de la GRE ${gre.numero}.`); return; }
    try {
      const nuevas: LineaEntrega[] = [];
      for (const m of gre.materiales_detalle) {
        const stock = (await buscarStockEntrega(m.codigo ?? '')).items.find(item => item.producto_id === m.producto_id);
        // Sin stock visible queda en cero: la pantalla avisa y el servidor sigue siendo la autoridad.
        nuevas.push({ producto: stock ?? { stock_id: 0, producto_id: m.producto_id, almacen_id: 0, almacen_codigo: '', almacen_nombre: '', codigo: m.codigo ?? '', descripcion: m.descripcion ?? '', marca: null, unidad: m.unidad ?? '', cantidad: '0', reservado: '0', disponible: '0' }, cantidad: m.cantidad });
      }
      invalidarSimulacion();
      setProyectoId(String(proyecto.id)); setBusquedaProyecto(proyecto.nombre); setFecha(gre.fecha_traslado); setLineas(nuevas); setGreExterna(gre); setExcepcionCodigo(''); setExcepcionMotivo(''); setError(null); setIntentado(false);
    } catch (e) {
      setError(obtenerError(e));
    }
  };
  // UAT-004: la GRE simulada fija proyecto, fecha y materiales; la URL la conserva al recargar.
  const setGreSimulada = (g: GreSimulada | null) => {
    setGreSimuladaEstado(g); setError(null);
    setParametros(actual => { const p = new URLSearchParams(actual); if (g) p.set('gre_simulada', String(g.id)); else p.delete('gre_simulada'); return p; }, { replace: true });
  };
  const elegirGreSimulada = async (g: GreSimulada) => {
    const proyecto = proyectos.find(item => item.id === g.proyecto_id);
    if (!proyecto) { setError(`No tienes acceso al proyecto de la GRE simulada ${g.numero}.`); return; }
    try {
      const nuevas: LineaEntrega[] = [];
      for (const m of g.materiales_detalle) {
        const stock = (await buscarStockEntrega(m.codigo ?? '')).items.find(item => item.producto_id === m.producto_id);
        nuevas.push({ producto: stock ?? { stock_id: 0, producto_id: m.producto_id, almacen_id: 0, almacen_codigo: '', almacen_nombre: '', codigo: m.codigo ?? '', descripcion: m.descripcion ?? '', marca: null, unidad: m.unidad ?? '', cantidad: '0', reservado: '0', disponible: '0' }, cantidad: m.cantidad });
      }
      invalidarSimulacion();
      setProyectoId(String(proyecto.id)); setBusquedaProyecto(proyecto.nombre); setFecha(g.fecha_traslado); setLineas(nuevas); setGreSimulada(g); setGreExterna(null); setExcepcionCodigo(''); setExcepcionMotivo(''); setError(null); setIntentado(false);
    } catch (e) {
      setError(obtenerError(e));
    }
  };
  useEffect(() => { void capacidadGreSimulada().then(setCapSim).catch(() => setCapSim({ habilitado: false, puede_emitir: false, puede_aprobar: false })); }, []);
  useEffect(() => {
    const pedida = Number(parametros.get('gre_simulada'));
    if (!capSim.habilitado || cargando || !pedida || greSimulada) return;
    let vigente = true;
    void obtenerGreSimulada(pedida).then(g => { if (vigente && g.movimiento_id === null) void elegirGreSimulada(g); else if (vigente) setGreSimulada(null); }).catch(() => { if (vigente) setGreSimulada(null); });
    return () => { vigente = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- una sola carga al conocer la capacidad y los proyectos
  }, [capSim.habilitado, cargando]);
  useEffect(() => {
    if (!sinGreIntegrada || cargando) return;
    let vigente = true;
    void cargarGreExternas().then(lista => {
      const pedida = lista.find(g => g.id === Number(parametros.get('gre')));
      if (vigente && pedida?.salida_ensayo_disponible) void elegirGreExterna(pedida);
    });
    return () => { vigente = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- una sola carga al conocer el módulo y los proyectos
  }, [sinGreIntegrada, cargando]);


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


  // El resumen se mantiene al día con la simulación existente; no descuenta stock. El servidor vuelve a validar al confirmar.
  useEffect(() => {
    if (entregaRegistrada || simulacion || !proyectoId || !fecha || lineas.length === 0 || lineas.some(errorDeLinea)) { setSimulando(false); return; }
    let cancelado = false;
    setSimulando(true);
    const temporizador = window.setTimeout(() => {
      void simularEntrega({ fecha, proyecto_id: Number(proyectoId), observacion: observacion.trim() || null, detalles: lineas.map(linea => ({ producto_id: linea.producto.producto_id, cantidad: Number(linea.cantidad) })) })
        .then(respuesta => { if (!cancelado) { setSimulacion(respuesta); setErrorSimulacion(null); } })
        .catch(e => { if (!cancelado) setErrorSimulacion(obtenerError(e)); })
        .finally(() => { if (!cancelado) setSimulando(false); });
    }, 400);
    return () => { cancelado = true; window.clearTimeout(temporizador); };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- simulacion: una simulación vigente no se repite
  }, [entregaRegistrada, simulacion === null, proyectoId, fecha, lineas, observacion]);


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


  const construirMateriales =
    (): { fecha: string; observacion: string | null; detalles: EntregaCrear["detalles"] } | null => {
      setError(null);

      if (!fecha) {
        setError(
          "Selecciona la fecha.",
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
        observacion:
          observacion.trim() ||
          null,
        detalles,
      };
    };


  const construirPayload =
    (): EntregaCrear | null => {
      setError(null);

      if (!proyectoId) {
        setError(
          "Selecciona un proyecto.",
        );

        return null;
      }

      const materiales =
        construirMateriales();

      if (!materiales) {
        return null;
      }

      return {
        ...materiales,
        proyecto_id:
          Number(proyectoId),
      };
    };


  // Revisa con la simulación vigente y pide la confirmación explícita antes de descontar stock.
  const excepcionValida = !!excepcionCodigo && excepcionMotivo.trim().length >= 10;
  const revisarYConfirmar = async () => {
    if (envioEnCurso.current) return;
    setIntentado(true);
    if (!proyectoId || !fecha || lineas.length === 0 || lineas.some(errorDeLinea) || (!greActiva && !greExterna && !greSimulada && !excepcionValida)) return;
    const datos = construirPayload();
    if (!datos) return;
    if (greSimulada && !greSimulada.salida_disponible) {
      // Puede haberse aprobado desde otra sesión: se consulta antes de avisar. El servidor vuelve a comprobarlo al confirmar.
      const actual = await obtenerGreSimulada(greSimulada.id).catch(() => greSimulada);
      setGreSimuladaEstado(actual);
      if (!actual.salida_disponible) {
        // UAT-006: la etapa real que deriva el servidor; nunca se pide un paso que ya consta como hecho.
        setError(`${actual.numero}: ${actual.flujo.texto}`);
        return;
      }
    }
    let revisada = simulacion;
    if (!revisada) {
      setProcesando(true);
      try {
        revisada = await simularEntrega(datos);
        setSimulacion(revisada);
      } catch (e) {
        setError(obtenerError(e));
        return;
      } finally {
        setProcesando(false);
      }
    }
    const continuar = await confirmarOperacion({
      title: greSimulada ? 'Confirmar salida sintética' : greExterna ? 'Confirmar salida de ensayo' : 'Confirmar entrega', confirmLabel: greSimulada ? 'Confirmar salida sintética' : greExterna ? 'Confirmar salida de ensayo' : 'Confirmar y descontar stock', cancelLabel: 'Volver a revisar',
      body: <>{tablaResumen(filas)}
        <dl className="dl"><dt>Proyecto</dt><dd>{busquedaProyecto}</dd><dt>Costo total</dt><dd>{formatearDinero(revisada.costo_total)}</dd>{greSimulada ? <><dt>GRE simulada</dt><dd>{greSimulada.numero}: aceptación simulada{greSimulada.requiere_aprobacion ? ` y aprobación interna de ${greSimulada.aprobada_por_nombre ?? 'un administrador'}` : '; la política de tu organización no exige aprobación interna adicional en este ensayo'}. No es una GRE emitida ni una CDR.</dd><dt>Ensayo</dt><dd>Descuenta el stock sintético de esta instancia de prueba. No es un despacho real.</dd></> : greExterna ? <><dt>GRE</dt><dd>{greExterna.numero}, verificada manualmente por {greExterna.verificado_por_nombre ?? 'otra persona'}. No equivale a una CDR.</dd><dt>Ensayo</dt><dd>Mueve el stock de esta instancia de prueba. No es un despacho real.</dd></> : greActiva ? <><dt>GRE</dt><dd>Se prepara primero, sin enviar a SUNAT. Si falla, no sale stock.</dd></> : <><dt>Sin GRE</dt><dd>{EXCEPCIONES.find(([codigo]) => codigo === excepcionCodigo)?.[1]}: {excepcionMotivo.trim()}. Queda en auditoría.</dd></>}</dl>
        <p>Se descontará el stock de {almacen}. Podrás anularla después indicando el motivo.</p></>,
    });
    if (continuar) await confirmarEntrega(revisada);
  };


  // Volver en móvil: lo escrito no se pierde sin avisar.
  const volverMovil = async () => {
    if (entregaRegistrada) { nuevaEntrega(); return; }
    const descartar = await confirmarOperacion({ title: 'Descartar esta entrega', body: <p>Aún no se registró nada. Se perderá lo que escribiste.</p>, confirmLabel: 'Descartar', cancelLabel: 'Seguir editando' });
    if (descartar) nuevaEntrega();
  };


  const confirmarEntrega =
    async (revisada: EntregaRespuesta | null) => {
      if (envioEnCurso.current) return;
      const datos =
        construirPayload();

      if (!datos) {
        return;
      }

      if (!revisada) {
        setError(
          "Primero debes simular la entrega.",
        );

        return;
      }

      envioEnCurso.current = true;
      setProcesando(true);
      setFallaSalida(null);
      let guia: GuiaGre | null | undefined = null;

      try {
        // La guía se prepara antes: si falla no sale stock y reintentar no puede duplicar la salida.
        guia = greActiva ? await prepararGuia.current?.() : null;
        if (greActiva && !guia) {
          document.querySelector('.gre-panel')?.scrollIntoView({ block: 'start', behavior: desplazamiento() });
          return;
        }

        const respuesta =
          await registrarEntrega({
            ...datos,
            clave_idempotencia: claveOperacion.current,
            ...(greExterna ? { gre_externa_id: greExterna.id } : greSimulada ? { gre_simulada_id: greSimulada.id } : guia ?{ guia_id: guia.id } : { excepcion_gre: { codigo: excepcionCodigo, motivo: excepcionMotivo.trim() } }),
          });
        guiaDeEntrega.current = guia?.id ?? null;
        // INVENTARIO_FISICO_PENDIENTE
        if (!("movimiento_id" in respuesta)) {
          nuevaEntrega();
          setAviso(`${respuesta.mensaje} Inventario: ${respuesta.inventario_codigo}.`);
          return;
        }

        setYaRegistrada(!!respuesta.repetida);
        setEntregaRegistrada(
          respuesta,
        );
        if (greSimulada) void obtenerGreSimulada(greSimulada.id).then(setGreSimuladaEstado).catch(() => undefined);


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
        // Sin respuesta del servidor no se puede afirmar que la salida no ocurrió.
        setFallaSalida({ conGuia: !!guia, sinRespuesta: !(axios.isAxiosError(e) && e.response) });
        setError(
          obtenerError(e),
        );

      } finally {
        setProcesando(false);
        envioEnCurso.current = false;
      }
    };

  const confirmarAnulacionEntrega =
    async () => {
      if (
        envioEnCurso.current
        || !entregaRegistrada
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

      envioEnCurso.current = true;
      const continuar = await confirmarOperacion({
        title: 'Anular entrega', destructive: true, confirmLabel: 'Confirmar anulación',
        body: <><p>Movimiento #{entregaRegistrada.movimiento_id}. Se conservará el historial y se restaurarán el stock y los lotes FIFO originales.</p>
          <p>Motivo: {motivo}</p>
          {guiaDeEntrega.current && <p>Esto revierte la salida física. La GRE no se anula sola: podrás cancelarla después, por separado.</p>}</>,
      });

      if (!continuar) {
        envioEnCurso.current = false;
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
        setGreActiva(false);
        if (greSimulada) void obtenerGreSimulada(greSimulada.id).then(setGreSimuladaEstado).catch(() => undefined);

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
        envioEnCurso.current = false;
      }
    };


  const nuevaEntrega = () => {
    setGreActiva(false);
    setEntregaVersion(actual => actual + 1);
    setAviso('');
    setFecha(fechaHoy());
    setProyectoId("");
    setBusquedaProyecto("");
    setGreExterna(null);
    setGreSimulada(null);
    if (sinGreIntegrada) void cargarGreExternas();
    claveOperacion.current = nuevaClaveOperacion();
    setExcepcionCodigo('');
    setExcepcionMotivo('');
    setYaRegistrada(false);
    guiaDeEntrega.current = null;
    setGreCancelada(false);
    setObservacion("");
    setLineas([]);
    setSimulacion(null);
    setEntregaRegistrada(null);
    setEntregaAnulada(null);
    setMostrarAnulacion(false);
    setMotivoAnulacion("");
    setError(null);
    setIntentado(false);
    setFallaSalida(null);
    setErrorSimulacion(null);

    setBusqueda("");
  };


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


  useEffect(() => { if (error) errorRef.current?.focus(); }, [error]);

  const post = !!entregaRegistrada;
  const hayLineas = lineas.length > 0;
  const almacen = productos[0]?.almacen_codigo ?? almacenPrincipal;
  const usuarioTexto = usuario ? `${usuario.nombre}, ${usuario.rol.charAt(0)}${usuario.rol.slice(1).toLocaleLowerCase('es')}` : '';
  const salir = () => { cerrarSesion(); navigate('/login', { replace: true }); };
  const titulo = post ? (entregaAnulada ? 'Entrega revertida' : 'Entrega registrada') : 'Nueva entrega';
  const bloqueado = !!fallaSalida?.sinRespuesta;
  const costo = simulacion ? formatearDinero(simulacion.costo_total) : null;
  const filas: FilaEntrega[] = post && !entregaAnulada
    ? entregaRegistrada.detalles.map(d => ({ id: d.producto_id, codigo: d.codigo, descripcion: d.descripcion, unidad: d.unidad, disponible: Number(d.stock_anterior), cantidad: d.cantidad, queda: Number(d.stock_nuevo), error: null }))
    : lineas.map(linea => {
      const disponible = Number(linea.producto.disponible), cantidad = Number(linea.cantidad);
      return { id: linea.producto.producto_id, codigo: linea.producto.codigo, descripcion: linea.producto.descripcion, unidad: linea.producto.unidad, disponible, cantidad: linea.cantidad, queda: disponible - (Number.isFinite(cantidad) ? cantidad : 0), error: errorDeLinea(linea) };
    });
  const stockActual = (id: number) => { const actual = productos.find(p => p.producto_id === id); return actual ? formatearNumero(actual.disponible) : 'consúltalo en Stock'; };
  const conExceso = lineas.filter(linea => errorDeLinea(linea) === 'exceso').length;
  const conInvalida = lineas.filter(linea => errorDeLinea(linea) === 'invalida').length;
  const faltaProyecto = intentado && !proyectoId;
  const faltaFecha = intentado && !fecha;
  const faltaExcepcion = intentado && !greActiva && !greExterna && !greSimulada && !excepcionValida;
  // Proyecto, fecha y materiales quedan fijados por el documento elegido (GRE externa o simulada).
  const fijadaPorDocumento = !!greExterna || !!greSimulada;
  const faltanParaSimulada = [...(!proyectoId ? ['el proyecto'] : []), ...(!fecha ? ['la fecha'] : []), ...(lineas.length === 0 ? ['los materiales'] : []),
    ...(lineas.some(errorDeLinea) ? ['cantidades válidas dentro del stock'] : [])];
  const datosParaSimulada = () => faltanParaSimulada.length ? null : { proyecto_id: Number(proyectoId), proyecto_nombre: busquedaProyecto, fecha, observacion: observacion.trim() || null,
    detalles: lineas.map(linea => ({ producto_id: linea.producto.producto_id, cantidad: Number(linea.cantidad), codigo: linea.producto.codigo, descripcion: linea.producto.descripcion, unidad: linea.producto.unidad })) };
  const problemas = intentado && !post ? [
    ...(faltaProyecto ? ['falta el proyecto'] : []), ...(faltaFecha ? ['falta la fecha'] : []), ...(faltaExcepcion ? ['falta justificar la salida sin GRE'] : []),
    ...(lineas.length === 0 ? ['falta agregar materiales'] : []),
    ...(conExceso ? [conExceso === 1 ? 'una cantidad supera el stock' : `${conExceso} cantidades superan el stock`] : []),
    ...(conInvalida ? [conInvalida === 1 ? 'una cantidad no es válida' : `${conInvalida} cantidades no son válidas`] : []),
  ] : [];
  const sinStock = !cargando && !hayLineas && !busqueda.trim() && !buscando && productos.length === 0;
  const bloqueoGre = greActiva && greEstado.faltantes.length > 0;
  const textoPrincipal = procesando ? 'Procesando...' : fallaSalida ? 'Reintentar entrega' : greSimulada ? 'Revisar y confirmar salida sintética' : greExterna ? 'Revisar y confirmar salida de ensayo' : greActiva ? 'Revisar y confirmar con GRE' : 'Revisar y confirmar';
  const motivoCosto = conExceso || conInvalida ? 'El costo se calcula al corregir la cantidad.' : simulando ? 'Calculando costo…' : errorSimulacion ?? 'El costo se calcula al elegir el proyecto.';
  const pieGre = post && !entregaAnulada ? greEstado.pie : null;

  const tablaResumen = (detalles: { id: number; descripcion: string; cantidad: string | number; unidad: string; queda: number; error: 'exceso' | 'invalida' | null; disponible: number }[]) => <table className="mk" aria-label="Materiales que saldrán"><thead><tr><th scope="col">Producto</th><th scope="col" className="n">Sale</th><th scope="col" className="n">Queda</th></tr></thead><tbody>
    {detalles.map(d => <tr key={d.id}><td>{d.descripcion}</td><td className="n">{formatearNumero(d.cantidad)} {d.unidad}</td><td className="n">{d.error === 'exceso' ? <span className="falta">Faltan {formatearNumero(Number(d.cantidad) - d.disponible)}</span> : `${formatearNumero(d.queda)} ${d.unidad}`}</td></tr>)}
  </tbody></table>;
  const desgloseFifo = simulacion && <details className="fif"><summary>Desglose FIFO ({simulacion.detalles.reduce((n, d) => n + d.fifo.length, 0)} lotes)</summary>
    <table className="mk" aria-label="Desglose FIFO"><thead><tr><th scope="col">Lote</th><th scope="col">Ingreso</th><th scope="col" className="n">Sale</th><th scope="col" className="n">Costo</th></tr></thead><tbody>
      {simulacion.detalles.flatMap(d => d.fifo.map(f => <tr key={`${d.producto_id}-${f.lote_id}`}><td>{d.codigo} #{f.lote_id}</td><td>{fechaCorta(f.fecha_entrada)}</td><td className="n">{formatearNumero(f.cantidad_consumida)}</td><td className="n">{formatearDinero(f.costo_total_real)}</td></tr>))}
    </tbody></table></details>;

  if (sinPermiso) return <div className="kx-page entregas-v2">
    <KxTopBar ruta="Entregas" actual="Nueva entrega" usuario={usuarioTexto} salir={salir} />
    <div className="mt"><h1>Nueva entrega</h1></div>
    <div className="ph ph2"><h1>Nueva entrega</h1></div>
    <div className="emp2" style={{ background: 'var(--mesa)', flex: 1 }}><h2>No tienes acceso al stock de {almacen}</h2><p>Para registrar entregas necesitas permiso de lectura sobre este almacén. Un administrador puede otorgártelo.</p></div>
  </div>;

  return (
    <div className={`kx-page entregas-v2${hayLineas || post ? ' kx-task' : ''}${post ? ' es-post' : ''}${entregaAnulada ? ' es-revertida' : ''}`} aria-busy={procesando || anulando}>
      {dialogoOperacion}
      <KxTopBar ruta="Entregas" actual={titulo} usuario={usuarioTexto} salir={salir} />
      <div className="mt">{(hayLineas || post) && <button type="button" onClick={() => void volverMovil()}>Volver</button>}<h1>{titulo}</h1></div>
      <div className="ph ph2"><h1>{titulo}</h1><small>desde {almacen}</small><div className="ac"><EvidenciasOperaciones entidad="entregas" etiqueta="Entregas anteriores" /></div></div>
      <div className="dv">
        <div className="dv-scroll">
          <div className="dv-izq">
            {capSim.habilitado && <div className="mw"><div className="msg mi sim-aviso" role="note"><p><b>Entorno de prueba.</b> {AVISO_ENSAYO}</p></div></div>}
            {aviso && <div className="mw"><div className="msg mi" role="status"><p>{aviso}</p></div></div>}
            {problemas.length > 0 && <div className="mw"><div className="msg me" role="alert"><p><b>Revisa {problemas.length === 1 ? '1 dato' : `${problemas.length} datos`}.</b> {problemas.join(' y ').replace(/^./, c => c.toLocaleUpperCase('es'))}. No salió nada del almacén.</p></div></div>}
            {error && !fallaSalida && !post && <div className="mw"><div ref={errorRef} tabIndex={-1} className="msg me" role="alert"><p><b>Revisa la entrega.</b> {error}</p></div></div>}
            {fallaSalida && <div className="mw"><div ref={errorRef} tabIndex={-1} className="msg me" role="alert">{fallaSalida.sinRespuesta
              ? <p><b>No se pudo confirmar si la salida se registró.</b> Reintenta: esta misma operación nunca crea una segunda salida. Los datos quedan bloqueados hasta saberlo.</p>
              : <p><b>La salida no se registró y no salió stock.</b> {error}{error && !/[.!?]$/.test(error) ? '.' : ''} {fallaSalida.conGuia ? 'La GRE preparada se conserva: reintentar no crea otra ni duplica la salida. Si cambias proyecto o materiales, la GRE se prepara de nuevo.' : ''}</p>}</div></div>}
            {cargando && <div role="status" style={{ padding: '16px 20px', color: 'var(--txt2)' }}>Cargando proyectos y stock…</div>}
            <fieldset className="entregas-campos" disabled={bloqueado}>{post || fijadaPorDocumento ? <div className="sc entregas-datos"><dl className="grd2 kv"><div><dt>Proyecto</dt><dd>{busquedaProyecto}</dd></div><div><dt>Fecha</dt><dd>{fechaCorta(fecha)}</dd></div><div><dt>Almacén</dt><dd>{almacen}</dd></div>{entregaRegistrada && <div><dt>Movimiento</dt><dd>#{entregaRegistrada.movimiento_id}</dd></div>}</dl></div> : <>
              <div className="entregas-cabecera">
                <div className="entregas-proyecto">
                  <CompraCombobox label="Proyecto" required value={busquedaProyecto} placeholder="Busca por nombre"
                    error={faltaProyecto ? 'Elige el proyecto que recibe el material.' : undefined}
                    options={proyectosFiltrados.map(proyecto => ({ id: proyecto.id, label: proyecto.nombre }))}
                    onChange={value => { setBusquedaProyecto(value); setProyectoId(''); invalidarSimulacion(); }}
                    onSelect={id => { setProyectoId(String(id)); setBusquedaProyecto(proyectos.find(proyecto => proyecto.id === id)?.nombre ?? ''); invalidarSimulacion(); }}>
                    {(busquedaProyecto || proyectoId) && <button type="button" className="compra-combobox-clear" aria-label="Limpiar proyecto" onMouseDown={event => event.preventDefault()} onClick={() => { setBusquedaProyecto(''); setProyectoId(''); invalidarSimulacion(); }}><IconCerrar size={16} aria-hidden="true" /></button>}
                  </CompraCombobox>
                </div>
                <div className="f"><label htmlFor="entrega-fecha">Fecha <i>*</i></label><input id="entrega-fecha" className="in" type="date" aria-invalid={faltaFecha || undefined} value={fecha} onChange={event => { setFecha(event.target.value); invalidarSimulacion(); }} /></div>
              </div>
              <div className="entregas-buscar">
                <CompraCombobox label="Agregar material" value={busqueda} loading={buscando} placeholder={movil ? 'Código o descripción' : 'Código o descripción. Solo aparece lo que tiene stock.'}
                  options={productos.map(producto => ({ id: producto.producto_id, label: `${producto.codigo} ${producto.descripcion}`, detail: `Disponible ${formatearNumero(producto.disponible)} ${producto.unidad}`, disabled: lineas.some(linea => linea.producto.producto_id === producto.producto_id) }))}
                  onChange={setBusqueda}
                  onSelect={id => { const producto = productos.find(item => item.producto_id === id); if (producto) { agregarProducto(producto); setBusqueda(''); } }} />
              </div>
            </>}
            {sinStock && !post && <div className="sc"><p style={{ fontWeight: 600 }}>{almacen} no tiene materiales con stock.</p><p style={{ margin: '4px 0 12px', color: 'var(--txt2)' }}>Las entregas salen de lo comprado. Registra una compra para tener stock disponible.</p><Link className="btn" to="/almacen/compras">Registrar compra</Link></div>}
            {!sinStock && !cargando && !hayLineas && !post && <div className="entregas-vacio">Aún no agregaste materiales. Busca arriba por código o descripción.</div>}
            {entregaAnulada && entregaRegistrada && <><div className="entregas-lineas entregas-revertida"><ErpDataTable<EntregaRegistradaDetalle> rows={entregaRegistrada.detalles} rowKey={d => d.producto_id} caption="Salida revertida" paginado={false} columns={[
              { key: 'material', label: 'Material', className: 'c-material', render: d => <><span className="cod">{d.codigo}</span> <span className="nom">{d.descripcion}</span><small className="solo-movil">Revertido: {formatearNumero(d.cantidad)} {d.unidad}. Stock actual: {stockActual(d.producto_id)}.</small></> },
              { key: 'unidad', label: 'Unidad', className: 'c-oculta', render: d => d.unidad },
              { key: 'revertido', label: 'Revertido', className: 'n c-oculta', render: d => formatearNumero(d.cantidad) },
              { key: 'actual', label: 'Stock actual', className: 'n c-oculta', render: d => stockActual(d.producto_id) },
            ]} /></div><div className="sc"><details className="fif"><summary>Detalle de la salida revertida</summary><table className="mk" aria-label="Detalle de la salida revertida"><thead><tr><th scope="col">Material</th><th scope="col" className="n">Había</th><th scope="col" className="n">Salió</th><th scope="col" className="n">Quedó</th></tr></thead><tbody>{entregaRegistrada.detalles.map(d => <tr key={d.producto_id}><td>{d.codigo}</td><td className="n">{formatearNumero(d.stock_anterior)}</td><td className="n">{formatearNumero(d.cantidad)}</td><td className="n">{formatearNumero(d.stock_nuevo)}</td></tr>)}</tbody></table></details></div></>}
            {filas.length > 0 && !entregaAnulada && <div className="entregas-lineas"><ErpDataTable<FilaEntrega> rows={filas} rowKey={fila => fila.id} caption="Materiales a entregar" paginado={false} columns={[
              { key: 'material', label: 'Material', className: 'c-material', render: fila => <><span className="cod">{fila.codigo}</span> <span className="nom">{fila.descripcion}</span><small className="solo-movil">Hay {formatearNumero(fila.disponible)} {fila.unidad}. {fila.error === 'exceso' ? <span className="falta">Faltan {formatearNumero(Number(fila.cantidad) - fila.disponible)} {fila.unidad}.</span> : `Quedan ${formatearNumero(fila.queda)} ${fila.unidad}.`}</small></> },
              { key: 'unidad', label: 'Unidad', className: 'c-oculta', render: fila => fila.unidad },
              { key: 'disponible', label: 'Disponible', className: 'n c-oculta', render: fila => formatearNumero(fila.disponible) },
              { key: 'cantidad', label: 'Cantidad', className: 'n c-cantidad', render: fila => post || fijadaPorDocumento ? <>{formatearNumero(fila.cantidad)}</> : <span className="qu"><input className="in q" type="text" aria-label={`Cantidad de ${fila.descripcion} en ${fila.unidad}`} aria-invalid={fila.error ? true : undefined} inputMode={esUnidadEntera(fila.unidad) ? 'numeric' : 'decimal'} value={fila.cantidad} onChange={event => cambiarCantidad(fila.id, sanitizarCantidad(event.target.value, fila.unidad))} /><span className="solo-movil">{fila.unidad}</span></span> },
              { key: 'queda', label: 'Queda', className: 'n c-oculta', render: fila => fila.error === 'exceso' ? <span className="falta">Faltan {formatearNumero(Number(fila.cantidad) - fila.disponible)}</span> : formatearNumero(fila.queda) },
              ...(post || fijadaPorDocumento ? [] : [{ key: 'accion', label: <span className="vh">Acciones</span>, className: 'n c-quitar', render: (fila: FilaEntrega) => <button type="button" className="btn bte" aria-label={`Quitar ${fila.descripcion}`} onClick={() => eliminarProducto(fila.id)}>Quitar</button> }]),
            ]} /></div>}
            {!post && hayLineas && <>
              {simulacion ? <div className="sc solo-movil">{desgloseFifo}</div> : <div className="sc solo-movil" style={{ color: 'var(--txt2)' }}>{motivoCosto}</div>}
              <div className="entregas-obs"><div className="f"><label htmlFor="entrega-obs">Observación</label><textarea id="entrega-obs" className="in" value={observacion} placeholder="Opcional" onChange={event => { setObservacion(event.target.value); invalidarSimulacion(); }} /></div></div>
            </>}
            </fieldset>
          </div>
          <aside className="pn" aria-label="Resumen de salida">
            {post ? <div className="sc"><div ref={exitoRef} tabIndex={-1}>{entregaAnulada ? <div className="msg mi" role="status"><p><b>Salida revertida; stock restaurado.</b> Movimiento #{entregaAnulada.movimiento_id}. Motivo: {entregaAnulada.motivo}</p></div>
              : greEstado.falloPosterior ? <div className="msg me" role="alert"><p><b>La entrega sí quedó registrada; falló {greEstado.falloPosterior.paso === 'reserva' ? 'la reserva del número' : 'la preparación del envío'}.</b> No la repitas: el stock ya salió una sola vez.{greEstado.falloPosterior.numero ? ` El número ${greEstado.falloPosterior.numero} sigue reservado.` : ''} Reintenta solo este paso. {greEstado.falloPosterior.detalle}</p></div>
                : <div className="msg mo" role="status"><p><b>Entrega registrada.</b> Movimiento #{entregaRegistrada.movimiento_id}. {yaRegistrada ? 'Ya estaba registrada: no se creó otra salida.' : 'El stock se descontó una sola vez.'}</p></div>}</div>{error && <div className="msg me" role="alert" style={{ marginTop: 8 }}><p>{error}</p></div>}</div>
              : <div className="pnh"><h2>Resumen de salida</h2><p>{hayLineas ? `${lineas.length} ${lineas.length === 1 ? 'material' : 'materiales'} desde ${almacen}.` : 'Aparecerá al agregar materiales.'}</p></div>}
            {!post && hayLineas && <div className="sc solo-escritorio">{tablaResumen(filas)}{simulacion ? desgloseFifo : <p style={{ color: 'var(--txt2)', marginTop: 8 }}>{motivoCosto}</p>}</div>}
            {post && !greActiva && !greExterna && !greSimulada && !entregaAnulada && <div className="sc"><h3>Documentos de este traslado</h3><dl className="dl"><dt>Entrega</dt><dd><span className="st so">Registrada</span></dd><dt>GRE</dt><dd><span className="st sn">Sin GRE: excepción registrada</span></dd></dl></div>}
            {!entregaAnulada && <GreEntregaSection key={entregaVersion} accion={prepararGuia} accionPie={accionPieGre} movimientoId={entregaRegistrada && !entregaAnulada ? entregaRegistrada.movimiento_id : null} entregaRevisada={simulacion !== null} onEstado={setGreEstado} activa={greActiva} onActivaChange={setGreActiva} proyectoId={proyectoId} proyectos={proyectos} construirMateriales={construirMateriales} disabled={procesando} />}
            {!greExterna && !greActiva && (!post || greSimulada) && <GreSimuladaPanel capacidad={capSim} usuarioId={usuario?.id ?? null} datos={datosParaSimulada} faltantes={faltanParaSimulada}
              gre={greSimulada} onGre={setGreSimulada} soloLectura={post} deshabilitado={bloqueado || procesando} onUsar={g => void elegirGreSimulada(g)} />}
            {sinGreIntegrada && !entregaAnulada && !greSimulada && <GreExternaSalida disponibles={greExternas} elegida={greExterna} soloLectura={post} deshabilitado={bloqueado || procesando} onElegir={gre => void elegirGreExterna(gre)} onQuitar={nuevaEntrega} />}
            {entregaAnulada && greExterna && <div className="sc"><p style={{ color: 'var(--txt2)' }}>La salida de ensayo se revirtió. La GRE {greExterna.numero} queda usada: no admite otra salida.</p></div>}
            {entregaAnulada && greSimulada && <div className="sc"><p style={{ color: 'var(--txt2)' }}>La salida sintética se revirtió y el stock se restauró. La GRE simulada {greSimulada.numero} queda usada: no admite otra salida.</p></div>}
            {!post && !greActiva && !greExterna && !greSimulada && hayLineas && <div className="sc stk entregas-excepcion">
              <div className="f"><label htmlFor="exc-codigo">Motivo de salida sin GRE <i>*</i></label><select id="exc-codigo" className="in" disabled={bloqueado} aria-invalid={faltaExcepcion && !excepcionCodigo ? true : undefined} value={excepcionCodigo} onChange={event => { setExcepcionCodigo(event.target.value); invalidarSimulacion(); }}><option value="">Selecciona…</option>{EXCEPCIONES.map(([codigo, nombre]) => <option key={codigo} value={codigo}>{nombre}</option>)}</select></div>
              <div className="f"><label htmlFor="exc-motivo">Justificación <i>*</i></label><textarea id="exc-motivo" className="in" maxLength={500} disabled={bloqueado} aria-invalid={faltaExcepcion && excepcionMotivo.trim().length < 10 ? true : undefined} value={excepcionMotivo} placeholder="Queda en auditoría" onChange={event => { setExcepcionMotivo(event.target.value); invalidarSimulacion(); }} /><small>Mínimo 10 caracteres. Queda en auditoría. Motivos en ensayo: pendientes de validación tributaria.</small></div>
            </div>}
            {entregaAnulada && guiaDeEntrega.current && !greCancelada && <div className="sc"><p style={{ color: 'var(--txt2)', marginBottom: 8 }}>La salida se revirtió. La GRE es un documento aparte: sigue vigente hasta que la canceles.</p><button type="button" className="btn" onClick={() => void cancelarGuia(guiaDeEntrega.current as number, 'Entrega anulada antes de llegar a SUNAT').then(() => setGreCancelada(true)).catch(e => setError(obtenerError(e)))}>Cancelar GRE</button></div>}
            {post && !entregaAnulada && <div className="sc"><h3>Lo que salió<span className="solo-movil">, para {busquedaProyecto}</span></h3>{tablaResumen(filas)}{desgloseFifo}</div>}
            {post && !entregaAnulada && <div className="sc">
              <p style={{ color: 'var(--txt2)' }}>Si fue un error, puedes anular la entrega indicando el motivo: restaura stock y lotes, y queda en auditoría.</p>
              {!mostrarAnulacion ? <button type="button" className="btn btd" style={{ marginTop: 8 }} disabled={anulando} onClick={() => { setMostrarAnulacion(true); setError(null); }}>Anular entrega</button>
                : <div className="stk" style={{ marginTop: 8 }}>
                  <div className="f"><label htmlFor="entrega-motivo">Motivo de anulación <i>*</i></label><textarea id="entrega-motivo" className="in" rows={3} maxLength={500} value={motivoAnulacion} placeholder="Ej.: Se digitó una cantidad incorrecta." disabled={anulando} onChange={event => setMotivoAnulacion(event.target.value)} /></div>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}><button type="button" className="btn" disabled={anulando} onClick={() => { setMostrarAnulacion(false); setMotivoAnulacion(''); }}>Cancelar</button><button type="button" className="btn btd" disabled={anulando || motivoAnulacion.trim().length < 5} onClick={() => void confirmarAnulacionEntrega()}>{anulando ? 'Anulando...' : 'Confirmar anulación'}</button></div>
                </div>}
            </div>}
          </aside>
        </div>
        <div className="dv-pie">
          {costo && !entregaAnulada && (post || simulacion) && (!greActiva || greEstado.conEntrega) && <div className="sl"><span>Costo total<span className="solo-escritorio"> de la salida</span></span><strong>{costo}</strong></div>}
          {post ? <div className="acb fila">
            {pieGre && <button type="button" className="btn btp" disabled={pieGre.deshabilitado} onClick={() => accionPieGre.current?.()}>{pieGre.texto}</button>}
            <button type="button" className={pieGre ? 'btn' : 'btn btp'} onClick={nuevaEntrega}>Nueva entrega</button>
          </div> : (!greActiva || greEstado.conEntrega) ? <div className={hayLineas ? 'acb' : 'acb sin-lineas'}>
            <button type="button" className="btn btp bmd" disabled={procesando || !hayLineas || bloqueoGre} onClick={() => void revisarYConfirmar()}>{textoPrincipal}</button>
            {!hayLineas && <small>Para confirmar faltan el proyecto o los materiales.</small>}
            {problemas.length > 0 && <small>Corrige {problemas.length === 1 ? 'el dato' : `los ${problemas.length} datos`} para continuar.</small>}
            {bloqueoGre && <small role="status">Para preparar la GRE falta: {greEstado.faltantes.join(', ')}.</small>}
          </div> : null}
        </div>
      </div>
    </div>
  );
}
