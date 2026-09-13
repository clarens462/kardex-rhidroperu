import {
  IconActualizar,
  IconAdjunto,
  IconBuscar,
  IconCerrar,
  IconDocumentoBuscar,
  IconDocumentoPendiente,
  IconDocumentoValidado,
} from "../ui/iconBank";
import {
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  obtenerControlDocumentario,
  revisarDocumentoCompra,
} from "../api/controlDocumentario";

import {
  CompraDocumentosPanel,
} from "../components/CompraDocumentosPanel";

import {
  ContabilidadDashboard,
} from "../components/ContabilidadDashboard";

import {
  useAuth,
} from "../auth/AuthContext";

import type {
  CompraDocumentalResumen,
  ControlDocumentarioRespuesta,
} from "../types/controlDocumentario";

import "./DocumentosPage.css";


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


function fechaPeru(
  valor: string,
): string {
  if (!valor) {
    return "—";
  }

  const partes = valor.split("-");

  if (partes.length !== 3) {
    return valor;
  }

  return `${partes[2]}/${partes[1]}/${partes[0]}`;
}


function obtenerMensajeError(
  error: unknown,
  fallback =
    "No se pudo cargar el control documentario.",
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

    if (
      typeof response?.data?.detail ===
      "string"
    ) {
      return response.data.detail;
    }
  }

  return fallback;
}


export function DocumentosPage() {
  const { usuario } = useAuth();

  const puedeRevisar =
    usuario?.rol === "ADMIN" ||
    usuario?.rol === "CONTABILIDAD";

  const [
    datos,
    setDatos,
  ] = useState<
    ControlDocumentarioRespuesta | null
  >(null);

  const [
    estado,
    setEstado,
  ] = useState("");

  const [
    area,
    setArea,
  ] = useState("");

  const [
    fechaDesde,
    setFechaDesde,
  ] = useState("");

  const [
    fechaHasta,
    setFechaHasta,
  ] = useState("");

  const [
    buscar,
    setBuscar,
  ] = useState("");

  const [
    cargando,
    setCargando,
  ] = useState(true);

  const [
    error,
    setError,
  ] = useState<string | null>(null);

  const [
    seleccionada,
    setSeleccionada,
  ] = useState<
    CompraDocumentalResumen | null
  >(null);


  const [
    observacionRevision,
    setObservacionRevision,
  ] = useState("");

  const [
    revisando,
    setRevisando,
  ] = useState<
    "VERIFICADA" | "OBSERVADA" | null
  >(null);

  const [
    errorRevision,
    setErrorRevision,
  ] = useState<string | null>(null);

  const [
    mensajeRevision,
    setMensajeRevision,
  ] = useState<string | null>(null);


  const cargar =
    useCallback(
      async () => {
        setCargando(true);
        setError(null);

        try {
          const resultado =
            await obtenerControlDocumentario({
              area:
                area || undefined,
              fecha_desde:
                fechaDesde || undefined,
              fecha_hasta:
                fechaHasta || undefined,
            });

          setDatos(resultado);

          if (seleccionada) {
            const actualizada =
              resultado.items.find(
                (item) =>
                  item.movimiento_id ===
                  seleccionada.movimiento_id,
              );

            if (actualizada) {
              setSeleccionada(
                actualizada,
              );
            }
          }
        } catch (e) {
          setError(
            obtenerMensajeError(e),
          );
        } finally {
          setCargando(false);
        }
      },
      [
        area,
        fechaDesde,
        fechaHasta,
        seleccionada?.movimiento_id,
      ],
    );


  useEffect(() => {
    void cargar();
  }, [
    area,
    fechaDesde,
    fechaHasta,
  ]);


  const itemsFiltrados =
    useMemo(
      () => {
        const items = (
          datos?.items ?? []
        ).filter(
          (item) =>
            !estado ||
            item.estado_documental ===
              estado,
        );

        const termino =
          buscar
            .trim()
            .toLowerCase();

        if (!termino) {
          return items;
        }

        return items.filter(
          (item) => {
            const texto = [
              item.movimiento_id,
              item.proveedor,
              item.almacen_codigo,
              item.area,
              item.tipo_documento,
              item.numero_documento,
              item.estado_documental,
              item.motivo_pendiente,
            ]
              .filter(
                (valor) =>
                  valor !== null &&
                  valor !== undefined,
              )
              .join(" ")
              .toLowerCase();

            return texto.includes(
              termino,
            );
          },
        );
      },
      [
        datos,
        buscar,
        estado,
      ],
    );


  const pendientes =
    useMemo(
      () =>
        datos?.items.filter(
          (item) =>
            item.estado_documental ===
            "PENDIENTE",
        ).length ?? 0,
      [datos],
    );


  const conDocumento =
    useMemo(
      () =>
        datos?.items.filter(
          (item) =>
            item
              .tiene_comprobante_principal,
        ).length ?? 0,
      [datos],
    );


  const revisarCompra = async (
    nuevoEstado:
      "VERIFICADA" | "OBSERVADA",
  ) => {
    if (!seleccionada) {
      return;
    }

    setErrorRevision(null);
    setMensajeRevision(null);

    if (
      nuevoEstado === "OBSERVADA" &&
      !observacionRevision.trim()
    ) {
      setErrorRevision(
        "Escribe la observación antes de marcar la compra como observada.",
      );

      return;
    }

    setRevisando(nuevoEstado);

    try {
      await revisarDocumentoCompra(
        seleccionada.movimiento_id,
        {
          estado: nuevoEstado,
          observacion:
            observacionRevision.trim() ||
            null,
        },
      );

      setMensajeRevision(
        nuevoEstado === "VERIFICADA"
          ? "Documentación verificada correctamente."
          : "Documentación observada. Se requiere una nueva versión del documento.",
      );

      await cargar();

    } catch (e) {
      setErrorRevision(
        obtenerMensajeError(
          e,
          "No se pudo registrar la revisión documental.",
        ),
      );

    } finally {
      setRevisando(null);
    }
  };


  const limpiarFiltros = () => {
    setEstado("");
    setArea("");
    setFechaDesde("");
    setFechaHasta("");
    setBuscar("");
    setSeleccionada(null);
    setObservacionRevision("");
    setErrorRevision(null);
    setMensajeRevision(null);
  };


  return (
    <div className="documentos-page">
      <div className="documentos-heading">
        <div>
          <div className="documentos-eyebrow">
            CONTROL DOCUMENTARIO
          </div>

          <h1>
            Documentación de compras
          </h1>

          <p>
            Consulta compras pendientes y
            completa sus comprobantes cuando
            sean entregados por el proveedor.
          </p>
        </div>

        <button
          type="button"
          className="documentos-refresh"
          onClick={() =>
            void cargar()
          }
          disabled={cargando}
        >
          <IconActualizar
            size={17}
            className={
              cargando
                ? "documentos-spin"
                : ""
            }
          />

          Actualizar
        </button>
      </div>

      {puedeRevisar && datos && (
        <ContabilidadDashboard
          items={datos.items}
          montoTotal={datos.monto_total}
          onFiltrarEstado={(nuevoEstado) => {
            setEstado((actual) =>
              actual === nuevoEstado
                ? ""
                : nuevoEstado,
            );

            setSeleccionada(null);
            setErrorRevision(null);
            setMensajeRevision(null);
          }}
          onSeleccionarCompra={(item) => {
            setSeleccionada(item);

            setObservacionRevision(
              item.observacion_contabilidad ||
                "",
            );

            setErrorRevision(null);
            setMensajeRevision(null);
          }}
        />
      )}

      {!puedeRevisar && (
      <section className="documentos-summary">
        <article>
          <IconDocumentoBuscar size={21} />

          <div>
            <span>
              Registros
            </span>

            <strong>
              {datos?.total_registros ??
                "—"}
            </strong>
          </div>
        </article>

        <article>
          <IconDocumentoPendiente size={21} />

          <div>
            <span>
              Pendientes
            </span>

            <strong>
              {pendientes}
            </strong>
          </div>
        </article>

        <article>
          <IconDocumentoValidado size={21} />

          <div>
            <span>
              Con comprobante
            </span>

            <strong>
              {conDocumento}
            </strong>
          </div>
        </article>

        <article>
          <IconAdjunto size={21} />

          <div>
            <span>
              Monto listado
            </span>

            <strong>
              {dinero(
                datos?.monto_total ??
                  0,
              )}
            </strong>
          </div>
        </article>
      </section>
      )}

      <section className="documentos-panel">
        <div className="documentos-filters">
          <div className="documentos-search">
            <IconBuscar size={17} />

            <input
              type="search"
              value={buscar}
              onChange={(event) =>
                setBuscar(
                  event.target.value,
                )
              }
              placeholder={
                "Buscar movimiento, proveedor, " +
                "documento o almacén"
              }
            />
          </div>

          <select
            value={estado}
            onChange={(event) => {
              setEstado(
                event.target.value,
              );
              setSeleccionada(null);
            }}
          >
            <option value="">
              Todos los estados
            </option>

            <option value="PENDIENTE">
              Pendiente
            </option>

            <option value="ADJUNTA">
              Adjunta
            </option>

            <option value="VERIFICADA">
              Verificada
            </option>

            <option value="OBSERVADA">
              Observada
            </option>
          </select>

          <select
            value={area}
            onChange={(event) => {
              setArea(
                event.target.value,
              );
              setSeleccionada(null);
            }}
          >
            <option value="">
              Todas las áreas
            </option>

            <option value="ALMACEN">
              Almacén
            </option>

            <option value="HSE">
              HSE
            </option>
          </select>

          <input
            type="date"
            value={fechaDesde}
            title="Fecha desde"
            onChange={(event) => {
              setFechaDesde(
                event.target.value,
              );
              setSeleccionada(null);
            }}
          />

          <input
            type="date"
            value={fechaHasta}
            title="Fecha hasta"
            onChange={(event) => {
              setFechaHasta(
                event.target.value,
              );
              setSeleccionada(null);
            }}
          />

          <button
            type="button"
            className="documentos-clear"
            onClick={limpiarFiltros}
          >
            Limpiar
          </button>
        </div>

        {error && (
          <div className="documentos-error">
            {error}
          </div>
        )}

        <div className="documentos-table-wrap">
          <table className="documentos-table">
            <thead>
              <tr>
                <th>Movimiento</th>
                <th>Fecha</th>
                <th>Proveedor</th>
                <th>Área / almacén</th>
                <th>Comprobante</th>
                <th>Estado</th>
                <th>Antigüedad</th>
                <th className="doc-number">
                  Total
                </th>
                <th></th>
              </tr>
            </thead>

            <tbody>
              {cargando ? (
                <tr>
                  <td
                    colSpan={9}
                    className="documentos-empty"
                  >
                    Cargando documentación...
                  </td>
                </tr>
              ) : (
                itemsFiltrados.length ===
                0
              ) ? (
                <tr>
                  <td
                    colSpan={9}
                    className="documentos-empty"
                  >
                    No se encontraron compras
                    con los filtros seleccionados.
                  </td>
                </tr>
              ) : (
                itemsFiltrados.map(
                  (item) => {
                    const activa =
                      seleccionada
                        ?.movimiento_id ===
                      item.movimiento_id;

                    return (
                      <tr
                        key={
                          item.movimiento_id
                        }
                        className={
                          activa
                            ? "selected"
                            : ""
                        }
                      >
                        <td>
                          <strong>
                            #
                            {
                              item
                                .movimiento_id
                            }
                          </strong>
                        </td>

                        <td>
                          {fechaPeru(
                            item.fecha,
                          )}
                        </td>

                        <td>
                          {item.proveedor ||
                            "—"}
                        </td>

                        <td>
                          <span className="doc-area">
                            {item.area}
                          </span>

                          <small>
                            {
                              item
                                .almacen_codigo
                            }
                          </small>
                        </td>

                        <td>
                          {item.numero_documento ? (
                            <>
                              <strong>
                                {
                                  item
                                    .tipo_documento
                                }
                              </strong>

                              <small>
                                {
                                  item
                                    .numero_documento
                                }
                              </small>
                            </>
                          ) : (
                            <>
                              <span className="doc-pending">
                                Pendiente
                              </span>

                              {item.motivo_pendiente && (
                                <small>
                                  {
                                    item
                                      .motivo_pendiente
                                  }
                                </small>
                              )}
                            </>
                          )}
                        </td>

                        <td>
                          <span
                            className={
                              "doc-status " +
                              item
                                .estado_documental
                                .toLowerCase()
                            }
                          >
                            {
                              item
                                .estado_documental
                            }
                          </span>
                        </td>

                        <td>
                          {
                            item
                              .antiguedad_dias
                          }{" "}
                          días
                        </td>

                        <td className="doc-number">
                          {dinero(
                            item.costo_total,
                          )}
                        </td>

                        <td>
                          <button
                            type="button"
                            className="documentos-action"
                            onClick={() => {
                              if (activa) {
                                setSeleccionada(null);
                                setObservacionRevision("");
                              } else {
                                setSeleccionada(item);
                                setObservacionRevision(
                                  item.observacion_contabilidad ||
                                    "",
                                );
                              }

                              setErrorRevision(null);
                              setMensajeRevision(null);
                            }}
                          >
                            {activa
                              ? "Cerrar"
                              : item
                                  .tiene_comprobante_principal
                                ? "Documentos"
                                : "Adjuntar"}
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

      {seleccionada && (
        <section className="documentos-selected">
          <div className="documentos-selected-head">
            <div>
              <strong>
                Compra #
                {
                  seleccionada
                    .movimiento_id
                }
              </strong>

              <span>
                {seleccionada.proveedor ||
                  "Sin proveedor"}
                {" · "}
                {
                  seleccionada
                    .almacen_codigo
                }
              </span>
            </div>

            <button
              type="button"
              onClick={() =>
                setSeleccionada(null)
              }
              title="Cerrar"
            >
              <IconCerrar size={18} />
            </button>
          </div>

          <CompraDocumentosPanel
            compra={{
              movimiento_id:
                seleccionada
                  .movimiento_id,

              estado_documental:
                seleccionada
                  .estado_documental,

              tipo_documento:
                seleccionada
                  .tipo_documento,

              numero_documento:
                seleccionada
                  .numero_documento,
            }}
            onCambio={cargar}
          />


          {seleccionada.observacion_contabilidad && (
            <div className="documentos-review-observation">
              <strong>
                {"Observación de Contabilidad"}
              </strong>

              <p>
                {
                  seleccionada
                    .observacion_contabilidad
                }
              </p>
            </div>
          )}

          {puedeRevisar &&
            seleccionada.estado_documental ===
              "ADJUNTA" && (
              <div className="documentos-review">
                <div className="documentos-review-heading">
                  <div>
                    <strong>
                      {"Revisión de Contabilidad"}
                    </strong>

                    <span>
                      {
                        "Revisa el documento adjunto antes de aprobarlo."
                      }
                    </span>
                  </div>
                </div>

                <label>
                  <span>
                    {"Observación"}
                  </span>

                  <textarea
                    value={observacionRevision}
                    onChange={(event) =>
                      setObservacionRevision(
                        event.target.value,
                      )
                    }
                    rows={3}
                    maxLength={2000}
                    placeholder={
                      "Obligatoria si el documento será observado."
                    }
                  />
                </label>

                {errorRevision && (
                  <div className="documentos-review-error">
                    {errorRevision}
                  </div>
                )}

                {mensajeRevision && (
                  <div className="documentos-review-success">
                    {mensajeRevision}
                  </div>
                )}

                <div className="documentos-review-actions">
                  <button
                    type="button"
                    className="observe"
                    disabled={
                      revisando !== null
                    }
                    onClick={() =>
                      void revisarCompra(
                        "OBSERVADA",
                      )
                    }
                  >
                    {revisando === "OBSERVADA"
                      ? "Guardando..."
                      : "Marcar observada"}
                  </button>

                  <button
                    type="button"
                    className="verify"
                    disabled={
                      revisando !== null
                    }
                    onClick={() =>
                      void revisarCompra(
                        "VERIFICADA",
                      )
                    }
                  >
                    {revisando === "VERIFICADA"
                      ? "Verificando..."
                      : "Verificar documento"}
                  </button>
                </div>
              </div>
            )}

          {seleccionada.estado_documental ===
            "OBSERVADA" && (
            <div className="documentos-review-state observed">
              <strong>
                Documento observado
              </strong>

              <span>
                {
                  "Debe adjuntarse una nueva versión para volver a revisarlo."
                }
              </span>
            </div>
          )}

          {seleccionada.estado_documental ===
            "VERIFICADA" && (
            <div className="documentos-review-state verified">
              <strong>
                {"Documentación verificada"}
              </strong>

              <span>
                {
                  "La revisión documental de esta compra esta cerrada."
                }
              </span>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
