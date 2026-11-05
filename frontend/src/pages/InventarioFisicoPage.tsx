import { almacenesOperativos } from '../api/almacenes';
import type { AlmacenesOperativos } from '../api/almacenes';
import {
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import {
  useLocation,
} from "react-router-dom";

import {
  analizarInventarioFisico,
  cancelarInventarioFisico,
  cerrarInventarioFisico,
  crearInventarioFisico,
  guardarConteosInventario,
  iniciarInventarioFisico,
  listarInventariosFisicos,
  obtenerInventarioFisico,
  simularCierreInventario,
  volverConteoInventario,
} from "../api/inventariosFisicos";

import type {
  InventarioDetalle,
  InventarioFisico,
  InventarioResultado,
} from "../types/inventarioFisico";

import "./InventarioFisicoPage.css";
import { ErpPageHeader, ErpState } from '../components/erp/ErpFeedback';
import { useErpConfirmation } from '../components/erp/useErpConfirmation';
import { puedeInventario, useCapacidadesInventario } from '../hooks/useCapacidadesInventario';


type FiltroCambio =
  | "TODOS"
  | "SIN_CAMBIO"
  | "AJUSTE_NEGATIVO"
  | "AJUSTE_POSITIVO";


function fechaLocalHoy(): string {
  const ahora = new Date();

  return [
    ahora.getFullYear(),
    String(
      ahora.getMonth() + 1,
    ).padStart(2, "0"),
    String(
      ahora.getDate(),
    ).padStart(2, "0"),
  ].join("-");
}


function formatearFecha(
  valor: string,
): string {
  const partes = valor.split("-");

  if (partes.length !== 3) {
    return valor;
  }

  return `${partes[2]}/${partes[1]}/${partes[0]}`;
}


function esUnidadEntera(
  unidad: string,
): boolean {
  const normalizada =
    unidad.trim().toLowerCase();

  return [
    "und",
    "par",
    "pares",
    "unidad",
    "unid",
    "u",
    "pz",
    "pza",
    "pieza",
    "pcs",
  ].includes(normalizada);
}


function sanitizarConteo(
  valor: string,
  unidad: string,
): string {
  const normalizado =
    valor.replace(",", ".");

  if (normalizado === "") {
    return "";
  }

  if (esUnidadEntera(unidad)) {
    const match =
      normalizado.match(/^\d+/);

    return match?.[0] ?? "";
  }

  const match =
    normalizado.match(
      /^\d*(?:\.\d{0,2})?/,
    );

  return match?.[0] ?? "";
}


function aNumero(
  valor: number | string | null,
): number {
  if (valor === null) {
    return 0;
  }

  const numero = Number(valor);

  return Number.isFinite(numero)
    ? numero
    : 0;
}


function formatearCantidad(
  valor: number | string | null,
): string {
  if (valor === null) {
    return "-";
  }

  return aNumero(valor).toLocaleString(
    "es-PE",
    {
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

  if (error instanceof Error) {
    return error.message;
  }

  return fallback;
}


function etiquetaEstado(
  estado: string,
): string {
  const etiquetas: Record<string, string> = {
    BORRADOR: "Pendiente de iniciar",
    EN_CONTEO: "En ajuste",
    EN_REVISION: "Revisión de cambios",
    CERRADO: "Actualizado",
    CANCELADO: "Cancelado",
  };

  return etiquetas[estado]
    ?? estado.replaceAll("_", " ");
}


function etiquetaResultado(
  resultado: InventarioResultado,
): string {
  const etiquetas: Record<
    InventarioResultado,
    string
  > = {
    PENDIENTE: "Pendiente",
    SIN_CAMBIO: "Sin cambio",
    AJUSTE_POSITIVO: "Aumenta",
    AJUSTE_NEGATIVO: "Disminuye",
  };

  return etiquetas[resultado];
}


function escaparHtml(
  valor: string,
): string {
  return valor
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}


function imprimirChecklist(
  inventario: InventarioFisico,
  avisar: (mensaje: string) => void,
): void {
  const ventana = window.open(
    "",
    "_blank",
    "width=1100,height=760",
  );

  if (!ventana) {
    avisar(
      "El navegador bloqueó la ventana de impresión. Permite las ventanas emergentes de Kardex y vuelve a intentarlo.",
    );
    return;
  }

  const filas = inventario.detalles
    .map((item, indice) => `
      <tr>
        <td>${indice + 1}</td>
        <td>${escaparHtml(item.codigo)}</td>
        <td>${escaparHtml(item.descripcion)}</td>
        <td>${escaparHtml(item.marca ?? "-")}</td>
        <td>${escaparHtml(item.unidad)}</td>
        <td class="blank"></td>
        <td class="blank wide"></td>
      </tr>
    `)
    .join("");

  ventana.document.write(`
    <!doctype html>
    <html lang="es">
      <head>
        <meta charset="utf-8" />
        <title>Hoja de conteo - ${escaparHtml(inventario.codigo)}</title>
        <style>
          @page { size: A4 landscape; margin: 10mm; }
          * { box-sizing: border-box; }
          body { margin: 0; color: #17231b; font-family: Arial, sans-serif; font-size: 10px; }
          h1 { margin: 0 0 6px; font-size: 19px; }
          .meta { display: flex; gap: 18px; margin-bottom: 10px; }
          table { width: 100%; border-collapse: collapse; }
          th, td { padding: 5px 6px; border: 1px solid #aeb8b1; vertical-align: top; }
          th { background: #edf2ee; text-align: left; }
          td.blank { height: 25px; min-width: 80px; }
          td.wide { min-width: 150px; }
        </style>
      </head>
      <body>
        <h1>Hoja de conteo - Ajuste de inventario</h1>
        <div class="meta">
          <strong>${escaparHtml(inventario.codigo)}</strong>
          <span>Fecha: ${escaparHtml(formatearFecha(inventario.fecha_ajuste))}</span>
          <span>Responsable: ${escaparHtml(inventario.responsable_nombre)}</span>
          <span>Almacén: ${escaparHtml(inventario.almacen_codigo)}</span>
        </div>
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th>Código</th>
              <th>Producto</th>
              <th>Marca</th>
              <th>Unidad</th>
              <th>Conteo físico</th>
              <th>Observación</th>
            </tr>
          </thead>
          <tbody>${filas}</tbody>
        </table>
      </body>
    </html>
  `);

  ventana.document.close();
  ventana.focus();

  window.setTimeout(
    () => ventana.print(),
    250,
  );
}


export default function InventarioFisicoPage() {
  // Only offer the actions the signed-in user can really execute (server guards stay authoritative).
  const capacidadesInv = useCapacidadesInventario();
  const puede = (accion: string) => puedeInventario(capacidadesInv, `inventarios_fisicos.${accion}`);
  const { request: confirmarOperacion, dialog: dialogoOperacion } = useErpConfirmation();
  const envioEnCurso = useRef(false);
  const cargaActual = useRef(0);
  const errorRef = useRef<HTMLDivElement>(null);
  const location = useLocation();

  const esContextoHse =
    location.pathname.startsWith(
      "/hse/",
    );

  const [
    almacenHseSeleccionado,
    setAlmacenHseSeleccionado,
  ] = useState<
    "HSE-EPP" | "HSE-BOT" | "HSE-KIT"
  >("HSE-EPP");

  const [operativos, setOperativos] = useState<AlmacenesOperativos | null>(null);
  useEffect(() => { void almacenesOperativos().then(setOperativos).catch(() => setOperativos(null)); }, []);
  const ROL_HSE = { "HSE-EPP": "EPP", "HSE-BOT": "BOTIQUIN", "HSE-KIT": "KIT" } as const;
  const codigoHse = (clave: keyof typeof ROL_HSE) => operativos?.[ROL_HSE[clave]]?.codigo ?? clave;
  const almacenCodigo =
    esContextoHse
      ? codigoHse(almacenHseSeleccionado)
      : operativos?.PRINCIPAL?.codigo ?? "";

  const [
    inventarios,
    setInventarios,
  ] = useState<InventarioFisico[]>([]);

  const [
    inventario,
    setInventario,
  ] = useState<InventarioFisico | null>(
    null,
  );

  const [
    fechaAjuste,
    setFechaAjuste,
  ] = useState(
    fechaLocalHoy(),
  );

  const [
    responsable,
    setResponsable,
  ] = useState("");

  const [
    observacionNuevo,
    setObservacionNuevo,
  ] = useState("");

  const [
    conteos,
    setConteos,
  ] = useState<Record<number, string>>(
    {},
  );

  const [
    observaciones,
    setObservaciones,
  ] = useState<Record<number, string>>(
    {},
  );

  const [
    busqueda,
    setBusqueda,
  ] = useState("");

  const [
    filtroCambio,
    setFiltroCambio,
  ] = useState<FiltroCambio>("TODOS");

  const [
    procesando,
    setProcesando,
  ] = useState(false);

  const [
    cargando,
    setCargando,
  ] = useState(true);

  const [
    error,
    setError,
  ] = useState<string | null>(null);

  const [
    mensaje,
    setMensaje,
  ] = useState<string | null>(null);


  const sincronizarFormulario = (
    actual: InventarioFisico,
  ) => {
    const nuevosConteos: Record<
      number,
      string
    > = {};

    const nuevasObservaciones: Record<
      number,
      string
    > = {};

    actual.detalles.forEach((item) => {
      nuevosConteos[item.id] =
        item.conteo_fisico === null
          ? ""
          : String(item.conteo_fisico);

      nuevasObservaciones[item.id] =
        item.observacion ?? "";
    });

    setConteos(nuevosConteos);
    setObservaciones(
      nuevasObservaciones,
    );
  };


  const seleccionarInventario =
    async (inventarioId: number) => {
      setProcesando(true);
      setError(null);
      setMensaje(null);

      try {
        const detalle =
          await obtenerInventarioFisico(
            inventarioId,
          );

        setInventario(detalle);
        sincronizarFormulario(detalle);
        setFiltroCambio("TODOS");
      } catch (e) {
        setError(
          obtenerMensajeError(
            e,
            "No se pudo cargar el ajuste.",
          ),
        );
      } finally {
        setProcesando(false);
      }
    };


  const cargarInventarios =
    async (
      seleccionarId?: number,
    ) => {
      const solicitud = ++cargaActual.current;
      setCargando(true);
      setError(null);

      try {
        const resultado =
          await listarInventariosFisicos({
            almacen_codigo: almacenCodigo,
          });
        if (solicitud !== cargaActual.current) return;

        setInventarios(resultado.items);

        const idObjetivo =
          seleccionarId
          ?? resultado.items.find(
            (item) =>
              item.estado === "EN_CONTEO"
              || item.estado === "EN_REVISION",
          )?.id
          ?? resultado.items[0]?.id;

        if (idObjetivo) {
          const detalle =
            await obtenerInventarioFisico(
              idObjetivo,
            );
          if (solicitud !== cargaActual.current) return;

          setInventario(detalle);
          sincronizarFormulario(detalle);
        } else {
          setInventario(null);
        }
      } catch (e) {
        if (solicitud !== cargaActual.current) return;
        setError(
          obtenerMensajeError(
            e,
            "No se pudo cargar el historial.",
          ),
        );
      } finally {
        if (solicitud === cargaActual.current) setCargando(false);
      }
    };


  useEffect(() => {
    setInventarios([]);
    setInventario(null);
    setConteos({});
    setObservaciones({});
    setBusqueda("");
    setFiltroCambio("TODOS");
    setError(null);
    setMensaje(null);

    void cargarInventarios();
    // Recarga al cambiar de almacén HSE.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [almacenCodigo]);


  const hayAjusteActivo = inventarios.some(
    (item) =>
      item.estado === "EN_CONTEO"
      || item.estado === "EN_REVISION",
  );

  const cambiarAlmacenHse = async (
    nuevoAlmacen: "HSE-EPP" | "HSE-BOT" | "HSE-KIT",
  ) => {
    if (
      !esContextoHse
      || nuevoAlmacen === almacenHseSeleccionado
      || procesando
      || cargando
      || envioEnCurso.current
    ) {
      return;
    }

    if (
      inventario?.estado === "EN_CONTEO"
      || inventario?.estado === "EN_REVISION"
    ) {
      envioEnCurso.current = true;
      const continuar = await confirmarOperacion({ title: 'Cambiar almacén HSE', confirmLabel: 'Cambiar almacén',
        body: <p>Vas a cambiar de {almacenCodigo} a {nuevoAlmacen}. Los conteos que no hayas guardado dejarán de mostrarse. Cancela para conservar el contexto actual.</p> });
      envioEnCurso.current = false;

      if (!continuar) {
        return;
      }
    }

    setCargando(true);
    setAlmacenHseSeleccionado(
      nuevoAlmacen,
    );
  };


  const detallesConteo = useMemo(
    () => {
      if (!inventario) {
        return [];
      }

      const texto =
        busqueda.trim().toLowerCase();

      if (!texto) {
        return inventario.detalles;
      }

      return inventario.detalles.filter(
        (item) =>
          [
            item.codigo,
            item.descripcion,
            item.marca ?? "",
          ]
            .join(" ")
            .toLowerCase()
            .includes(texto),
      );
    },
    [
      inventario,
      busqueda,
    ],
  );


  const detallesResumen = useMemo(
    () => {
      if (!inventario) {
        return [];
      }

      const texto =
        busqueda.trim().toLowerCase();

      return inventario.detalles.filter(
        (item) => {
          const coincideFiltro =
            filtroCambio === "TODOS"
            || item.resultado
              === filtroCambio;

          if (!coincideFiltro) {
            return false;
          }

          if (!texto) {
            return true;
          }

          return [
            item.codigo,
            item.descripcion,
            item.marca ?? "",
          ]
            .join(" ")
            .toLowerCase()
            .includes(texto);
        },
      );
    },
    [
      inventario,
      filtroCambio,
      busqueda,
    ],
  );


  const crearEIniciarAjuste =
    async () => {
      if (envioEnCurso.current) return;
      const responsableLimpio =
        responsable.trim();

      if (!fechaAjuste) {
        setError(
          "Selecciona la fecha del ajuste.",
        );
        return;
      }

      if (!responsableLimpio) {
        setError(
          "Ingresa el nombre del responsable.",
        );
        return;
      }

      envioEnCurso.current = true;
      const continuar = await confirmarOperacion({ title: 'Iniciar inventario físico', confirmLabel: 'Iniciar conteo',
        body: <><p>Almacén: {almacenCodigo}. Responsable: {responsableLimpio}. Fecha: {fechaAjuste}.</p>
          <p>El servidor congelará el stock de referencia. Las operaciones que se registren durante el conteo permanecerán en cola hasta finalizar.</p></> });

      if (!continuar) {
        envioEnCurso.current = false;
        return;
      }

      setProcesando(true);
      setError(null);
      setMensaje(null);

      try {
        const creado =
          await crearInventarioFisico({
            almacen_codigo: almacenCodigo,
            fecha_ajuste: fechaAjuste,
            responsable_nombre:
              responsableLimpio,
            observacion:
              observacionNuevo.trim()
              || null,
          });

        const iniciado =
          await iniciarInventarioFisico(
            creado.id,
          );

        setInventario(iniciado);
        sincronizarFormulario(iniciado);

        setResponsable("");
        setObservacionNuevo("");
        setBusqueda("");
        setFiltroCambio("TODOS");

        setMensaje(
          "Ajuste iniciado. Ya puedes imprimir la hoja de conteo o ingresar las cantidades físicas.",
        );

        await cargarInventarios(
          iniciado.id,
        );
      } catch (e) {
        setError(
          obtenerMensajeError(
            e,
            "No se pudo iniciar el ajuste de inventario.",
          ),
        );
      } finally {
        setProcesando(false);
        envioEnCurso.current = false;
      }
    };


  const iniciarBorrador = async () => {
    if (!inventario) {
      return;
    }

    setProcesando(true);
    setError(null);
    setMensaje(null);

    try {
      const iniciado =
        await iniciarInventarioFisico(
          inventario.id,
        );

      setInventario(iniciado);
      sincronizarFormulario(iniciado);

      setMensaje(
        "Ajuste iniciado.",
      );

      await cargarInventarios(
        iniciado.id,
      );
    } catch (e) {
      setError(
        obtenerMensajeError(
          e,
          "No se pudo iniciar el ajuste.",
        ),
      );
    } finally {
      setProcesando(false);
    }
  };


  const revisarCambios = async () => {
    if (!inventario) {
      return;
    }

    const faltantes =
      inventario.detalles.filter(
        (item) => {
          const valor =
            conteos[item.id]?.trim()
            ?? "";

          return (
            valor === ""
            || !Number.isFinite(
              Number(valor),
            )
            || Number(valor) < 0
          );
        },
      );

    if (faltantes.length > 0) {
      const primero = faltantes[0];

      setError(
        `Falta ingresar el conteo físico de ${faltantes.length} producto${faltantes.length === 1 ? "" : "s"}.`,
      );

      window.setTimeout(
        () => {
          const elemento =
            document.getElementById(
              `conteo-${primero.id}`,
            );

          elemento?.scrollIntoView({
            behavior: "smooth",
            block: "center",
          });

          if (
            elemento
            instanceof HTMLInputElement
          ) {
            elemento.focus();
          }
        },
        50,
      );

      return;
    }

    const detalles = inventario.detalles
      .map((item) => ({
        detalle_id: item.id,
        conteo_fisico:
          Number(conteos[item.id]),
        observacion:
          observaciones[item.id]?.trim()
          || null,
      }));

    setProcesando(true);
    setError(null);
    setMensaje(null);

    try {
      const guardado =
        await guardarConteosInventario(
          inventario.id,
          {
            detalles,
          },
        );

      const revisado =
        await analizarInventarioFisico(
          guardado.id,
        );

      setInventario(revisado);
      sincronizarFormulario(revisado);
      setFiltroCambio("TODOS");
      setBusqueda("");

      setMensaje(
        "Revisa la tabla de cambios antes de actualizar el inventario.",
      );

      await cargarInventarios(
        revisado.id,
      );
    } catch (e) {
      setError(
        obtenerMensajeError(
          e,
          "No se pudieron calcular los cambios.",
        ),
      );
    } finally {
      setProcesando(false);
    }
  };


  const volverAConteo = async () => {
    if (!inventario) {
      return;
    }

    setProcesando(true);
    setError(null);
    setMensaje(null);

    try {
      const actualizado =
        await volverConteoInventario(
          inventario.id,
        );

      setInventario(actualizado);
      sincronizarFormulario(actualizado);
      setBusqueda("");
      setFiltroCambio("TODOS");

      setMensaje(
        "Puedes corregir el conteo físico.",
      );

      await cargarInventarios(
        actualizado.id,
      );
    } catch (e) {
      setError(
        obtenerMensajeError(
          e,
          "No se pudo volver al conteo.",
        ),
      );
    } finally {
      setProcesando(false);
    }
  };


  const actualizarInventario = async () => {
    if (!inventario || envioEnCurso.current) {
      return;
    }

    envioEnCurso.current = true;
    const continuar = await confirmarOperacion({ title: 'Cerrar inventario físico', destructive: true, confirmLabel: 'Actualizar inventario',
      body: <><p>{inventario.codigo} · {almacenCodigo} · Fecha {inventario.fecha_ajuste}.</p>
        <p>Se aplicarán {inventario.resumen.ajustes_positivos} ajustes positivos y {inventario.resumen.ajustes_negativos} negativos según el conteo revisado. Operaciones pendientes: {inventario.resumen.operaciones_pendientes}.</p>
        <p>El backend validará el cierre, actualizará el stock y procesará su cola. Revisa las diferencias antes de confirmar.</p></> });

    if (!continuar) {
      envioEnCurso.current = false;
      return;
    }

    setProcesando(true);
    setError(null);
    setMensaje(null);

    try {
      await simularCierreInventario(
        inventario.id,
        {
          fecha: inventario.fecha_ajuste,
        },
      );

      const cerrado =
        await cerrarInventarioFisico(
          inventario.id,
          {
            fecha: inventario.fecha_ajuste,
          },
        );

      setInventario(cerrado);
      sincronizarFormulario(cerrado);
      setFiltroCambio("TODOS");

      setMensaje(
        "Inventario actualizado correctamente.",
      );

      await cargarInventarios(
        cerrado.id,
      );
    } catch (e) {
      setError(
        obtenerMensajeError(
          e,
          "No se pudo actualizar el inventario.",
        ),
      );
    } finally {
      setProcesando(false);
      envioEnCurso.current = false;
    }
  };


  const cancelarAjuste = async () => {
    if (!inventario || envioEnCurso.current) {
      return;
    }

    envioEnCurso.current = true;
    const continuar = await confirmarOperacion({ title: 'Cancelar inventario físico', destructive: true, confirmLabel: 'Cancelar inventario',
      body: <p>{inventario.codigo} · {almacenCodigo}. Se conservará el historial y no se aplicarán las diferencias del conteo. El servidor comprobará las operaciones pendientes.</p> });

    if (!continuar) {
      envioEnCurso.current = false;
      return;
    }

    setProcesando(true);
    setError(null);
    setMensaje(null);

    try {
      const cancelado =
        await cancelarInventarioFisico(
          inventario.id,
        );

      setInventario(cancelado);

      setMensaje(
        "Ajuste cancelado.",
      );

      await cargarInventarios(
        cancelado.id,
      );
    } catch (e) {
      setError(
        obtenerMensajeError(
          e,
          "No se pudo cancelar el ajuste.",
        ),
      );
    } finally {
      setProcesando(false);
      envioEnCurso.current = false;
    }
  };


  const rellenarConteoConStock = () => {
    if (
      !inventario
      || inventario.estado !== "EN_CONTEO"
    ) {
      return;
    }

    const nuevosConteos: Record<
      number,
      string
    > = {};

    inventario.detalles.forEach(
      (item) => {
        nuevosConteos[item.id] =
          String(
            aNumero(
              item.stock_sistema,
            ),
          );
      },
    );

    setConteos(nuevosConteos);
    setError(null);
    setMensaje(
      "Conteo rellenado automáticamente con el stock actual.",
    );
  };


  const generarDatosPrueba = () => {
    if (
      !inventario
      || inventario.estado !== "EN_CONTEO"
    ) {
      return;
    }

    const nuevosConteos: Record<
      number,
      string
    > = {};

    inventario.detalles.forEach(
      (item) => {
        nuevosConteos[item.id] =
          String(
            aNumero(
              item.stock_sistema,
            ),
          );
      },
    );

    const negativo =
      inventario.detalles.find(
        (item) =>
          aNumero(
            item.stock_sistema,
          ) >= 1,
      );

    const positivo =
      inventario.detalles.find(
        (item) =>
          item.id !== negativo?.id,
      );

    if (negativo) {
      nuevosConteos[negativo.id] =
        String(
          Math.max(
            0,
            aNumero(
              negativo.stock_sistema,
            ) - 1,
          ),
        );
    }

    if (positivo) {
      nuevosConteos[positivo.id] =
        String(
          aNumero(
            positivo.stock_sistema,
          ) + 1,
        );
    }

    setConteos(nuevosConteos);
    setError(null);
    setMensaje(
      "Datos de prueba generados: un producto disminuye, otro aumenta y los demás conservan el stock actual.",
    );
  };


  useEffect(() => { if (error) errorRef.current?.focus(); }, [error]);
  return (
    <div className="inventario-page erp-page" aria-busy={procesando}>
      {dialogoOperacion}
      <ErpPageHeader module={esContextoHse ? 'HSE' : 'Almacén'} title={esContextoHse ? 'Inventario físico HSE' : 'Inventario físico'} description="Registra el conteo, revisa las diferencias y confirma el cierre del almacén seleccionado." />

      {esContextoHse && (
        <section
          className="inventario-card hse-almacen-selector"
        >
          <div className="hse-almacen-selector-head">
            <div>
              <strong>
                Selecciona el almacén HSE
              </strong>
              <span>
                El historial, conteo y operaciones
                pendientes corresponden únicamente
                al almacén seleccionado.
              </span>
            </div>

            <span className="hse-almacen-current">
              {almacenCodigo}
            </span>
          </div>

          <div className="hse-almacen-grid">
            <button
              type="button"
              className={
                "hse-almacen-card"
                + (
                  almacenHseSeleccionado === "HSE-EPP"
                    ? " is-active"
                    : ""
                )
              }
              aria-pressed={
                almacenHseSeleccionado === "HSE-EPP"
              }
              disabled={procesando || cargando}
              onClick={() =>
                cambiarAlmacenHse(
                  "HSE-EPP",
                )
              }
            >
              <span className="hse-almacen-card-title">
                EPP
              </span>
              <strong>{codigoHse("HSE-EPP")}</strong>
              <small>
                Equipos de protección personal
              </small>
              {almacenHseSeleccionado === "HSE-EPP" && (
                <em>Seleccionado</em>
              )}
            </button>

            <button
              type="button"
              className={
                "hse-almacen-card"
                + (
                  almacenHseSeleccionado === "HSE-BOT"
                    ? " is-active"
                    : ""
                )
              }
              aria-pressed={
                almacenHseSeleccionado === "HSE-BOT"
              }
              disabled={procesando || cargando}
              onClick={() =>
                cambiarAlmacenHse(
                  "HSE-BOT",
                )
              }
            >
              <span className="hse-almacen-card-title">
                Botiquines
              </span>
              <strong>{codigoHse("HSE-BOT")}</strong>
              <small>
                Insumos y reposiciones de botiquines
              </small>
              {almacenHseSeleccionado === "HSE-BOT" && (
                <em>Seleccionado</em>
              )}
            </button>

            <button
              type="button"
              className={
                "hse-almacen-card"
                + (
                  almacenHseSeleccionado === "HSE-KIT"
                    ? " is-active"
                    : ""
                )
              }
              aria-pressed={
                almacenHseSeleccionado === "HSE-KIT"
              }
              disabled={procesando || cargando}
              onClick={() =>
                cambiarAlmacenHse(
                  "HSE-KIT",
                )
              }
            >
              <span className="hse-almacen-card-title">
                Kit antiderrame
              </span>
              <strong>{codigoHse("HSE-KIT")}</strong>
              <small>
                Inventario de kits antiderrame
              </small>
              {almacenHseSeleccionado === "HSE-KIT" && (
                <em>Seleccionado</em>
              )}
            </button>
          </div>
        </section>
      )}
{puede('crear') ? (<section className="inventario-card ajuste-create-card">
        <div className="ajuste-create-grid">
          <label>
            <span>Fecha del ajuste *</span>

            <input
              type="date"
              value={fechaAjuste}
              onChange={(event) =>
                setFechaAjuste(
                  event.target.value,
                )
              }
              disabled={
                procesando
                || hayAjusteActivo
              }
            />
          </label>

          <label>
            <span>Responsable *</span>

            <input
              type="text"
              value={responsable}
              onChange={(event) =>
                setResponsable(
                  event.target.value,
                )
              }
              placeholder="Nombre de la persona encargada"
              disabled={
                procesando
                || hayAjusteActivo
              }
            />
          </label>

          <label>
            <span>Observación</span>

            <input
              type="text"
              value={observacionNuevo}
              onChange={(event) =>
                setObservacionNuevo(
                  event.target.value,
                )
              }
              placeholder="Opcional"
              disabled={
                procesando
                || hayAjusteActivo
              }
            />
          </label>

          <button
            type="button"
            className="inventario-primary"
            disabled={
              procesando
              || hayAjusteActivo
              || !fechaAjuste
              || !responsable.trim()
            }
            onClick={() =>
              void crearEIniciarAjuste()
            }
          >
            Ajuste de inventario
          </button>
        </div>

        {hayAjusteActivo && (
          <p className="ajuste-active-note">
            Ya existe un ajuste de inventario
            en curso para {almacenCodigo}.
          </p>
        )}
      </section>) : (<section className="inventario-card ajuste-create-card inventario-solo-lectura" role="note">
        <strong>Solo consulta</strong>
        <span>Tu cuenta puede revisar los ajustes de inventario registrados, pero no registrar, contar, cerrar ni cancelar ajustes.</span>
      </section>)}

      <div className="inventario-layout">
        <aside className="inventario-history" aria-label="Historial de inventarios">
          <div className="inventario-section-head">
            <div>
              <strong>Historial</strong>
              <span>Ajustes realizados</span>
            </div>

            <button
              type="button"
              className="inventario-link"
              disabled={cargando}
              onClick={() =>
                void cargarInventarios()
              }
            >
              Actualizar
            </button>
          </div>

          {cargando ? (
            <ErpState kind="loading" title="Cargando historial…" />
          ) : inventarios.length === 0 ? (
            <ErpState kind="empty" title="Sin inventarios" description={puede('crear') ? "Inicia un conteo para este almacén cuando corresponda." : "Aún no hay inventarios físicos registrados para este almacén."} />
          ) : (
            <div className="inventario-history-list">
              {inventarios.map((item) => (
                <button
                  type="button"
                  key={item.id}
                  disabled={procesando || cargando}
                  className={
                    inventario?.id === item.id
                      ? "inventario-history-item active"
                      : "inventario-history-item"
                  }
                  onClick={() =>
                    void seleccionarInventario(
                      item.id,
                    )
                  }
                >
                  <div className="history-main">
                    <strong>{item.codigo}</strong>
                    <span>
                      {formatearFecha(
                        item.fecha_ajuste,
                      )}
                    </span>
                    <span className="history-responsable">
                      {item.responsable_nombre}
                    </span>
                  </div>

                  <span
                    className={
                      `inventario-status status-${item.estado.toLowerCase()}`
                    }
                  >
                    {etiquetaEstado(
                      item.estado,
                    )}
                  </span>
                </button>
              ))}
            </div>
          )}
        </aside>

        <div className="inventario-main">
          {error && (
            <div
              className="inventario-alert error"
              role="alert"
              ref={errorRef}
              tabIndex={-1}
            >
              {error}
            </div>
          )}

          {mensaje && (
            <div
              className="inventario-alert success"
              role="status"
            >
              {mensaje}
            </div>
          )}

          {!inventario ? (
            <section className="inventario-card inventario-empty-main">
              <strong>
                {puede('crear') ? 'Inicia un ajuste de inventario o selecciona uno del historial.' : 'Selecciona un inventario del historial para consultarlo.'}
              </strong>
            </section>
          ) : (
            <>
              <section className="inventario-card ajuste-meta-card">
                <div>
                  <span className="inventario-eyebrow">
                    {inventario.almacen_codigo}
                  </span>
                  <h2>{inventario.codigo}</h2>
                </div>

                <div className="ajuste-meta">
                  <div>
                    <span>Fecha</span>
                    <strong>
                      {formatearFecha(
                        inventario.fecha_ajuste,
                      )}
                    </strong>
                  </div>

                  <div>
                    <span>Responsable</span>
                    <strong>
                      {inventario.responsable_nombre}
                    </strong>
                  </div>

                  <div>
                    <span>Estado</span>
                    <strong>
                      {etiquetaEstado(
                        inventario.estado,
                      )}
                    </strong>
                  </div>
                </div>

                <div className="ajuste-actions">
                  {inventario.estado === "BORRADOR" && puede('iniciar') && (
                    <button
                      type="button"
                      className="inventario-primary"
                      disabled={procesando}
                      onClick={() =>
                        void iniciarBorrador()
                      }
                    >
                      Iniciar ajuste
                    </button>
                  )}

                  {inventario.estado === "EN_CONTEO" && (
                    <>
                      <button
                        type="button"
                        className="inventario-secondary"
                        onClick={() =>
                          imprimirChecklist(
                            inventario,
                            setError,
                          )
                        }
                      >
                        Imprimir hoja de conteo
                      </button>

                      {puede('cancelar') && (<button
                        type="button"
                        className="inventario-danger"
                        disabled={procesando}
                        onClick={() =>
                          void cancelarAjuste()
                        }
                      >
                        Cancelar ajuste
                      </button>)}
                    </>
                  )}
                </div>
              </section>

              {inventario.estado === "EN_CONTEO" && (
                <section className="inventario-card">
                  <div className="inventario-toolbar">
                    <div>
                      <strong>
                        Ingreso del conteo físico
                      </strong>

                      <span>
                        Digita exactamente lo registrado
                        en la hoja de conteo.
                      </span>
                    </div>

                    <input
                      type="search"
                      value={busqueda}
                      onChange={(event) =>
                        setBusqueda(
                          event.target.value,
                        )
                      }
                      placeholder="Buscar código, producto o marca"
                    />
                  </div>

                  <div className="inventario-table-wrap" role="region" aria-label="Conteo físico por producto" tabIndex={0}>
                    <table className="inventario-table">
                      <caption>Conteo físico por producto y unidad</caption>
                      <thead>
                        <tr>
                          <th scope="col">Código</th>
                          <th scope="col">Producto</th>
                          <th scope="col">Unidad</th>
                          <th className="num">
                            Conteo físico
                          </th>
                          <th>Observación</th>
                        </tr>
                      </thead>

                      <tbody>
                        {detallesConteo.map(
                          (item) => (
                            <tr key={item.id}>
                              <td>
                                <strong>
                                  {item.codigo}
                                </strong>
                              </td>

                              <td>
                                <span>
                                  {item.descripcion}
                                </span>

                                {item.marca && (
                                  <small>
                                    {item.marca}
                                  </small>
                                )}
                              </td>

                              <td>
                                {item.unidad}
                              </td>

                              <td className="num">
                                <input
                                  id={`conteo-${item.id}`}
                                  aria-label={`Conteo físico de ${item.descripcion} (${item.unidad})`}
                                  disabled={procesando || cargando || !puede('conteos.editar')}
                                  className="inventario-count-input"
                                  type="text"
                                  inputMode={
                                    esUnidadEntera(
                                      item.unidad,
                                    )
                                      ? "numeric"
                                      : "decimal"
                                  }
                                  value={
                                    conteos[
                                      item.id
                                    ] ?? ""
                                  }
                                  placeholder={
                                    esUnidadEntera(
                                      item.unidad,
                                    )
                                      ? "0"
                                      : "0.00"
                                  }
                                  onChange={(
                                    event,
                                  ) =>
                                    setConteos(
                                      (actual) => ({
                                        ...actual,
                                        [item.id]:
                                          sanitizarConteo(
                                            event
                                              .target
                                              .value,
                                            item.unidad,
                                          ),
                                      }),
                                    )
                                  }
                                />
                              </td>

                              <td>
                                <input
                                  className="inventario-observation-input"
                                  aria-label={`Observación del conteo de ${item.descripcion}`}
                                  disabled={procesando || cargando || !puede('conteos.editar')}
                                  type="text"
                                  value={
                                    observaciones[
                                      item.id
                                    ] ?? ""
                                  }
                                  onChange={(
                                    event,
                                  ) =>
                                    setObservaciones(
                                      (actual) => ({
                                        ...actual,
                                        [item.id]:
                                          event
                                            .target
                                            .value,
                                      }),
                                    )
                                  }
                                />
                              </td>
                            </tr>
                          ),
                        )}
                      </tbody>
                    </table>
                  </div>

                  <div className="inventario-footer-actions">
                    <span>
                      Al continuar verás una tabla
                      comparativa antes de actualizar
                      el stock.
                    </span>

                    {import.meta.env.DEV && (
                      <div className="inventario-test-actions">
                        <span className="inventario-test-label">
                          Solo para pruebas
                        </span>

                        <button
                          type="button"
                          className="inventario-test-button"
                          disabled={procesando}
                          onClick={
                            rellenarConteoConStock
                          }
                        >
                          Rellenar con stock actual
                        </button>

                        <button
                          type="button"
                          className="inventario-test-button"
                          disabled={procesando}
                          onClick={
                            generarDatosPrueba
                          }
                        >
                          Generar datos de prueba
                        </button>
                      </div>
                    )}

                    {puede('conteos.editar') && puede('analizar') && (<button
                      type="button"
                      className="inventario-primary"
                      disabled={procesando}
                      onClick={() =>
                        void revisarCambios()
                      }
                    >
                      Revisar cambios
                    </button>)}
                  </div>
                </section>
              )}

              {(inventario.estado === "EN_REVISION"
                || inventario.estado === "CERRADO") && (
                <section className="inventario-card">
                  <div className="inventario-toolbar">
                    <div>
                      <strong>
                        Resumen de cambios
                      </strong>

                      <span>
                        Revisa las diferencias antes
                        de actualizar el inventario.
                      </span>
                    </div>

                    <input
                      type="search"
                      value={busqueda}
                      onChange={(event) =>
                        setBusqueda(
                          event.target.value,
                        )
                      }
                      placeholder="Buscar código, producto o marca"
                    />
                  </div>

                  <div className="cambio-filtros">
                    <button
                      type="button"
                      className={
                        filtroCambio === "TODOS"
                          ? "active"
                          : ""
                      }
                      onClick={() =>
                        setFiltroCambio("TODOS")
                      }
                    >
                      Todos
                    </button>

                    <button
                      type="button"
                      className={
                        filtroCambio === "SIN_CAMBIO"
                          ? "active"
                          : ""
                      }
                      onClick={() =>
                        setFiltroCambio(
                          "SIN_CAMBIO",
                        )
                      }
                    >
                      Sin cambio
                    </button>

                    <button
                      type="button"
                      className={
                        filtroCambio
                          === "AJUSTE_NEGATIVO"
                          ? "active negative"
                          : "negative"
                      }
                      onClick={() =>
                        setFiltroCambio(
                          "AJUSTE_NEGATIVO",
                        )
                      }
                    >
                      Disminuyeron
                    </button>

                    <button
                      type="button"
                      className={
                        filtroCambio
                          === "AJUSTE_POSITIVO"
                          ? "active positive"
                          : "positive"
                      }
                      onClick={() =>
                        setFiltroCambio(
                          "AJUSTE_POSITIVO",
                        )
                      }
                    >
                      Aumentaron
                    </button>
                  </div>

                  <div className="inventario-table-wrap" role="region" aria-label="Diferencias del inventario físico" tabIndex={0}>
                    <table className="inventario-table">
                      <caption>Stock, conteo y diferencias revisadas</caption>
                      <thead>
                        <tr>
                          <th scope="col">Código</th>
                          <th scope="col">Producto</th>
                          <th className="num" scope="col">
                            Stock anterior
                          </th>
                          <th className="num">
                            Conteo físico
                          </th>
                          <th className="num">
                            Diferencia
                          </th>
                          <th>Resultado</th>
                        </tr>
                      </thead>

                      <tbody>
                        {detallesResumen.map(
                          (
                            item: InventarioDetalle,
                          ) => (
                            <tr key={item.id}>
                              <td>
                                <strong>
                                  {item.codigo}
                                </strong>
                              </td>

                              <td>
                                <span>
                                  {item.descripcion}
                                </span>

                                {item.marca && (
                                  <small>
                                    {item.marca}
                                  </small>
                                )}
                              </td>

                              <td className="num">
                                {formatearCantidad(
                                  item.stock_sistema,
                                )}
                              </td>

                              <td className="num">
                                {formatearCantidad(
                                  item.conteo_fisico,
                                )}
                              </td>

                              <td
                                className={
                                  `num diferencia ${aNumero(
                                    item.diferencia,
                                  ) > 0
                                    ? "positive"
                                    : aNumero(
                                        item.diferencia,
                                      ) < 0
                                      ? "negative"
                                      : ""}`
                                }
                              >
                                {aNumero(
                                  item.diferencia,
                                ) > 0
                                  ? "+"
                                  : ""}
                                {formatearCantidad(
                                  item.diferencia,
                                )}
                              </td>

                              <td>
                                <span
                                  className={
                                    `resultado resultado-${item.resultado.toLowerCase()}`
                                  }
                                >
                                  {etiquetaResultado(
                                    item.resultado,
                                  )}
                                </span>
                              </td>
                            </tr>
                          ),
                        )}

                        {detallesResumen.length === 0 && (
                          <tr>
                            <td
                              colSpan={6}
                              className="inventario-empty"
                            >
                              No hay productos con
                              este filtro.
                            </td>
                          </tr>
                        )}
                      </tbody>
                    </table>
                  </div>

                  {inventario.estado === "EN_REVISION" && (
                    <div className="inventario-footer-actions review-actions">
                      {puede('volver_conteo') && (<button
                        type="button"
                        className="inventario-secondary"
                        disabled={procesando}
                        onClick={() =>
                          void volverAConteo()
                        }
                      >
                        Corregir conteo
                      </button>)}

                      {puede('cerrar') && (<button
                        type="button"
                        className="inventario-primary"
                        disabled={procesando}
                        onClick={() =>
                          void actualizarInventario()
                        }
                      >
                        Actualizar inventario
                      </button>)}
                    </div>
                  )}
                </section>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
