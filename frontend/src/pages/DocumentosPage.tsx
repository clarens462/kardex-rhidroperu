import { EvidenciasOperaciones } from '../components/AdjuntosOperativos';
import {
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
  useRef,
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
import { ErpPageHeader } from '../components/erp/ErpFeedback';
import { ErpPagination } from '../components/erp/ErpDataTable';
import { useErpConfirmation } from '../components/erp/useErpConfirmation';
import { descargarCsv } from '../utils/exportarCsv';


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
  const {request,dialog}=useErpConfirmation();
  const solicitud=useRef(0),revisionLock=useRef(false),selectedRef=useRef<HTMLElement>(null),errorRef=useRef<HTMLDivElement>(null);
  const [documentoBusy,setDocumentoBusy]=useState(false);
  const [paginacion,setPaginacion]=useState({key:'',page:1});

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
      async (signal?:AbortSignal) => {
        const seq=++solicitud.current;
        setCargando(true);
        setError(null);
        if(fechaDesde&&fechaHasta&&fechaDesde>fechaHasta){setError('La fecha inicial no puede ser posterior a la fecha final. Corrige el rango para actualizar la consulta.');setCargando(false);return;}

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

          if(seq!==solicitud.current||signal?.aborted)return;
          setDatos(resultado);
          setSeleccionada(actual=>actual ? resultado.items.find(item=>item.movimiento_id===actual.movimiento_id)||null : null);
        } catch (e) {
          if(seq!==solicitud.current||signal?.aborted)return;
          setError(
            obtenerMensajeError(e),
          );
        } finally {
          if(seq===solicitud.current&&!signal?.aborted)setCargando(false);
        }
      },
      [
        area,
        fechaDesde,
        fechaHasta,
      ],
    );


  useEffect(() => {
    const controller=new AbortController();void cargar(controller.signal);return()=>controller.abort();
  }, [cargar]);
  useEffect(()=>{selectedRef.current?.focus();},[seleccionada?.movimiento_id]);
  useEffect(()=>{if(errorRevision)errorRef.current?.focus();},[errorRevision]);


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


  // Documentary history export: the filtered rows exactly as confirmed by the server (no recalculation).
  function exportarHistorial(){
    descargarCsv(`historial-documental-${new Date().toISOString().slice(0,10)}.csv`,[['Compra','Expediente','Fecha','Área','Almacén','Proveedor','Tipo documento','Número documento','Estado documental','Motivo pendiente','Observación contabilidad','Comprobante principal','Tipo comprobante','Versión comprobante','Subido el','Antigüedad (días)','Prioridad','Costo total (S/)'],
      ...itemsFiltrados.map(i=>[i.movimiento_id,i.expediente_compra_id,i.fecha,i.area,i.almacen_codigo,i.proveedor,i.tipo_documento,i.numero_documento,i.estado_documental,i.motivo_pendiente,i.observacion_contabilidad,i.tiene_comprobante_principal?'Sí':'No',i.comprobante_tipo,i.comprobante_version,i.fecha_subida_comprobante,i.antiguedad_dias,i.prioridad,i.costo_total])]);
  }
  const paginaKey=JSON.stringify([buscar,estado,area,fechaDesde,fechaHasta]);
  const paginas=Math.max(1,Math.ceil(itemsFiltrados.length/25));
  const pagina=Math.min(paginacion.key===paginaKey ? paginacion.page : 1,paginas);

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
    if (!seleccionada||documentoBusy||revisionLock.current) {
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

    revisionLock.current=true;
    setRevisando(nuevoEstado);

    try {
      if(!await request({title:nuevoEstado==='VERIFICADA'?'Verificar documentación':'Observar documentación',confirmLabel:nuevoEstado==='VERIFICADA'?'Confirmar verificación':'Confirmar observación',body:<><p>Compra #{seleccionada.movimiento_id} · {seleccionada.proveedor} · {seleccionada.numero_documento||'Sin número'}.</p><p>Estado actual: {seleccionada.estado_documental}.</p><p>{observacionRevision.trim()||'Sin observación adicional.'}</p><p>La revisión quedará registrada en el expediente. Esta acción no registra un pago ni modifica el stock.</p></>}))return;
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
      revisionLock.current=false;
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
      {dialog}
      <fieldset className="documentos-context-controls" disabled={documentoBusy||revisando!==null}><legend className="sr-only">Consulta de documentos</legend>
      <ErpPageHeader title="Documentación de compras" description="Compras, comprobantes privados, versiones y revisión documental." actions={<><button type="button" className="erp-button" disabled={cargando} onClick={()=>void cargar()}>Actualizar control documentario</button><button type="button" className="erp-button" disabled={cargando||!!error||!itemsFiltrados.length} onClick={exportarHistorial} title="Archivo CSV con los filtros aplicados; se abre en Excel.">Exportar historial CSV (Excel)</button></>}/>
      <div className="adjuntos-actions" aria-label="Archivos operativos"><EvidenciasOperaciones entidad="compras" /><EvidenciasOperaciones entidad="entregas" /><EvidenciasOperaciones entidad="devoluciones" /></div>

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
              aria-label="Buscar compras documentadas"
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
            aria-label="Filtrar estado documental"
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
            aria-label="Filtrar área documental"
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

          <label className="documentos-date">
            <span>Desde</span>
            <input
              type="date"
              value={fechaDesde}
              onChange={(event) => {
                setFechaDesde(
                  event.target.value,
                );
                setSeleccionada(null);
              }}
            />
          </label>

          <label className="documentos-date">
            <span>Hasta</span>
            <input
              type="date"
              value={fechaHasta}
              onChange={(event) => {
                setFechaHasta(
                  event.target.value,
                );
                setSeleccionada(null);
              }}
            />
          </label>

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

        <div className="documentos-table-wrap" role="region" aria-label="Control documentario" tabIndex={0}>
          <table className="documentos-table"><caption>Compras y estado de su expediente documental</caption>
            <thead>
              <tr>
                <th scope="col">Movimiento</th>
                <th scope="col">Fecha</th>
                <th scope="col">Proveedor</th>
                <th scope="col">Área / almacén</th>
                <th scope="col">Comprobante</th>
                <th scope="col">Estado</th>
                <th scope="col">Antigüedad</th>
                <th scope="col" className="doc-number">
                  Total
                </th>
                <th scope="col"><span className="sr-only">Acciones</span></th>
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
                itemsFiltrados.slice((pagina-1)*25,pagina*25).map(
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

      <ErpPagination page={pagina} pages={paginas} total={itemsFiltrados.length} disabled={cargando||documentoBusy||revisando!==null} onChange={page=>setPaginacion({key:paginaKey,page})}/>
      </fieldset>
      {seleccionada && (
        <section ref={selectedRef} tabIndex={-1} aria-label="Expediente seleccionado" className="documentos-selected">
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
              title="Cerrar" disabled={documentoBusy||revisando!==null}
            >
              <IconCerrar size={18} />
            </button>
          </div>

          <CompraDocumentosPanel
            disabled={revisando!==null}
            onBusy={setDocumentoBusy}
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
            ["ADJUNTA","VERIFICADA"].includes(seleccionada.estado_documental) && (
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
                    disabled={documentoBusy||revisando!==null}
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
                  <div ref={errorRef} tabIndex={-1} role="alert" className="documentos-review-error">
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
                      revisando !== null||documentoBusy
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
                      revisando !== null||documentoBusy||seleccionada.estado_documental!=='ADJUNTA'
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
                  "Documentación validada. Si detectas un problema, registra una observación con motivo."
                }
              </span>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
