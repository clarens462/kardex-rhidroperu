import {
  IconAdvertencia,
  IconContabilidad,
  IconDocumentoBuscar,
  IconExito,
  IconPendiente,
} from "../ui/iconBank";

import type {
  CompraDocumentalResumen,
} from "../types/controlDocumentario";

import "./ContabilidadDashboard.css";


interface Props {
  items: CompraDocumentalResumen[];
  montoTotal: string;

  onFiltrarEstado?: (
    estado: string,
  ) => void;

  onSeleccionarCompra?: (
    item: CompraDocumentalResumen,
  ) => void;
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


function sumarMonto(
  items: CompraDocumentalResumen[],
): number {
  return items.reduce(
    (total, item) =>
      total + Number(
        item.costo_total || 0,
      ),
    0,
  );
}


function fechaPeru(
  valor: string,
): string {
  const partes = valor.split("-");

  if (partes.length !== 3) {
    return valor;
  }

  return (
    `${partes[2]}/` +
    `${partes[1]}/` +
    partes[0]
  );
}


function ordenPrioridad(
  valor: string,
): number {
  const prioridad:
    Record<string, number> = {
      CRITICO: 0,
      URGENTE: 1,
      ATENCION: 2,
      NORMAL: 3,
      CERRADO: 4,
    };

  return prioridad[valor] ?? 5;
}


function textoAccion(
  estado: string,
): string {
  if (estado === "ADJUNTA") {
    return "Revisar";
  }

  if (estado === "OBSERVADA") {
    return "Ver observacion";
  }

  return "Ver pendiente";
}


export function ContabilidadDashboard({
  items,
  montoTotal,
  onFiltrarEstado,
  onSeleccionarCompra,
}: Props) {
  const pendientes = items.filter(
    (item) =>
      item.estado_documental ===
      "PENDIENTE",
  );

  const adjuntas = items.filter(
    (item) =>
      item.estado_documental ===
      "ADJUNTA",
  );

  const observadas = items.filter(
    (item) =>
      item.estado_documental ===
      "OBSERVADA",
  );

  const verificadas = items.filter(
    (item) =>
      item.estado_documental ===
      "VERIFICADA",
  );

  const criticas = items.filter(
    (item) =>
      item.prioridad === "CRITICO" ||
      item.prioridad === "URGENTE",
  );

  const mayorCantidad = Math.max(
    pendientes.length,
    adjuntas.length,
    observadas.length,
    verificadas.length,
    1,
  );

  const estados = [
    {
      estado: "PENDIENTE",
      etiqueta: "Pendientes",
      cantidad: pendientes.length,
    },
    {
      estado: "ADJUNTA",
      etiqueta: "Por revisar",
      cantidad: adjuntas.length,
    },
    {
      estado: "OBSERVADA",
      etiqueta: "Observadas",
      cantidad: observadas.length,
    },
    {
      estado: "VERIFICADA",
      etiqueta: "Verificadas",
      cantidad: verificadas.length,
    },
  ];

  const antiguedad = [
    {
      etiqueta: "0-3 dias",
      cantidad: items.filter(
        (item) =>
          item.antiguedad_dias <= 3,
      ).length,
    },
    {
      etiqueta: "4-7 dias",
      cantidad: items.filter(
        (item) =>
          item.antiguedad_dias >= 4 &&
          item.antiguedad_dias <= 7,
      ).length,
    },
    {
      etiqueta: "8-15 dias",
      cantidad: items.filter(
        (item) =>
          item.antiguedad_dias >= 8 &&
          item.antiguedad_dias <= 15,
      ).length,
    },
    {
      etiqueta: ">15 dias",
      cantidad: items.filter(
        (item) =>
          item.antiguedad_dias > 15,
      ).length,
    },
  ];

  const cola = items
    .filter(
      (item) =>
        item.estado_documental !==
        "VERIFICADA",
    )
    .sort((a, b) => {
      const estadosOrden:
        Record<string, number> = {
          OBSERVADA: 0,
          ADJUNTA: 1,
          PENDIENTE: 2,
        };

      const porEstado =
        (estadosOrden[
          a.estado_documental
        ] ?? 9) -
        (estadosOrden[
          b.estado_documental
        ] ?? 9);

      if (porEstado !== 0) {
        return porEstado;
      }

      const porPrioridad =
        ordenPrioridad(a.prioridad) -
        ordenPrioridad(b.prioridad);

      if (porPrioridad !== 0) {
        return porPrioridad;
      }

      return (
        b.antiguedad_dias -
        a.antiguedad_dias
      );
    })
    .slice(0, 8);

  const proveedores = Object.values(
    items.reduce<
      Record<
        string,
        {
          nombre: string;
          cantidad: number;
          monto: number;
          pendientes: number;
          observadas: number;
        }
      >
    >(
      (acumulado, item) => {
        const nombre =
          item.proveedor ||
          "Sin proveedor";

        if (!acumulado[nombre]) {
          acumulado[nombre] = {
            nombre,
            cantidad: 0,
            monto: 0,
            pendientes: 0,
            observadas: 0,
          };
        }

        const fila =
          acumulado[nombre];

        fila.cantidad += 1;
        fila.monto += Number(
          item.costo_total || 0,
        );

        if (
          item.estado_documental ===
          "PENDIENTE"
        ) {
          fila.pendientes += 1;
        }

        if (
          item.estado_documental ===
          "OBSERVADA"
        ) {
          fila.observadas += 1;
        }

        return acumulado;
      },
      {},
    ),
  )
    .sort(
      (a, b) =>
        b.monto - a.monto,
    )
    .slice(0, 5);

  const areas = Object.values(
    items.reduce<
      Record<
        string,
        {
          nombre: string;
          cantidad: number;
          monto: number;
          porRevisar: number;
        }
      >
    >(
      (acumulado, item) => {
        const nombre = item.area;

        if (!acumulado[nombre]) {
          acumulado[nombre] = {
            nombre,
            cantidad: 0,
            monto: 0,
            porRevisar: 0,
          };
        }

        const fila =
          acumulado[nombre];

        fila.cantidad += 1;
        fila.monto += Number(
          item.costo_total || 0,
        );

        if (
          item.estado_documental ===
          "ADJUNTA"
        ) {
          fila.porRevisar += 1;
        }

        return acumulado;
      },
      {},
    ),
  ).sort(
    (a, b) =>
      b.monto - a.monto,
  );

  return (
    <section id="resumen-contabilidad" className="conta-dashboard" aria-label="Resumen contable documental">
      <header className="conta-summary-heading"><h2>Resumen contable documental</h2><p>Compras disponibles según área y fechas. Los indicadores abren sus expedientes y filtros.</p></header>
      <div className="conta-kpis">
        <button
          type="button"
          className="conta-kpi"
          onClick={() =>
            onFiltrarEstado?.("ADJUNTA")
          }
        >
          <IconDocumentoBuscar size={21} />

          <div>
            <span>
              Por revisar
            </span>

            <strong>
              {adjuntas.length}
            </strong>

            <small>
              {dinero(
                sumarMonto(adjuntas),
              )}
            </small>
          </div>
        </button>

        <article className="conta-kpi">
          <IconContabilidad size={21} />

          <div>
            <span>
              Monto listado
            </span>

            <strong>
              {dinero(montoTotal)}
            </strong>

            <small>
              {items.length} compras
            </small>
          </div>
        </article>

        <button
          type="button"
          className="conta-kpi"
          onClick={() =>
            onFiltrarEstado?.(
              "OBSERVADA",
            )
          }
        >
          <IconAdvertencia size={21} />

          <div>
            <span>
              Observadas
            </span>

            <strong>
              {observadas.length}
            </strong>

            <small>
              {dinero(
                sumarMonto(observadas),
              )}
            </small>
          </div>
        </button>

        <button
          type="button"
          className="conta-kpi"
          onClick={() =>
            onFiltrarEstado?.(
              "VERIFICADA",
            )
          }
        >
          <IconExito size={21} />

          <div>
            <span>
              Verificadas
            </span>

            <strong>
              {verificadas.length}
            </strong>

            <small>
              {dinero(
                sumarMonto(verificadas),
              )}
            </small>
          </div>
        </button>

        <article className="conta-kpi">
          <IconPendiente size={21} />

          <div>
            <span>
              {"Urgentes / críticas"}
            </span>

            <strong>
              {criticas.length}
            </strong>

            <small>
              {"Requieren atención"}
            </small>
          </div>
        </article>
      </div>

      <div className="conta-analysis">
        <article className="conta-card">
          <div className="conta-card-title">
            <div>
              <strong>
                Estado documental
              </strong>

              <span>
                {"Distribución actual"}
              </span>
            </div>
          </div>

          <div className="conta-bars">
            {estados.map((item) => (
              <button
                type="button"
                key={item.estado}
                aria-label={`${item.etiqueta}: ${item.cantidad} compras. Filtrar estado.`}
                onClick={() =>
                  onFiltrarEstado?.(
                    item.estado,
                  )
                }
              >
                <div className="conta-bar-label">
                  <span>
                    {item.etiqueta}
                  </span>

                  <strong>
                    {item.cantidad}
                  </strong>
                </div>

                <div className="conta-bar-track">
                  <div
                    className="conta-bar-value"
                    style={{
                      width:
                        `${
                          (
                            item.cantidad /
                            mayorCantidad
                          ) * 100
                        }%`,
                    }}
                  />
                </div>
              </button>
            ))}
          </div>
        </article>

        <article className="conta-card">
          <div className="conta-card-title">
            <div>
              <strong>
                {"Antigüedad documental"}
              </strong>

              <span>
                Tiempo desde la compra
              </span>
            </div>
          </div>

          <div className="conta-aging">
            {antiguedad.map(
              (grupo) => (
                <div
                  key={grupo.etiqueta}
                  className="conta-aging-item"
                >
                  <span>
                    {grupo.etiqueta}
                  </span>

                  <strong>
                    {grupo.cantidad}
                  </strong>
                </div>
              ),
            )}
          </div>
        </article>
      </div>

      <div className="conta-work-grid">
        <article className="conta-card conta-queue-card">
          <div className="conta-card-title">
            <div>
              <strong>
                {"Cola de atención"}
              </strong>

              <span>
                Compras que requieren una
                acción documental
              </span>
            </div>
          </div>

          <div className="conta-queue">
            {cola.length === 0 ? (
              <div className="conta-empty">
                No hay compras pendientes
                de atención.
              </div>
            ) : (
              cola.map((item) => (
                <div
                  className="conta-queue-row"
                  key={item.movimiento_id}
                >
                  <div className="conta-queue-priority">
                    <span
                      className={
                        "conta-priority " +
                        item.prioridad
                          .toLowerCase()
                      }
                    >
                      {item.prioridad}
                    </span>
                  </div>

                  <div className="conta-queue-main">
                    <strong>
                      Compra #
                      {item.movimiento_id}
                    </strong>

                    <span>
                      {item.proveedor ||
                        "Sin proveedor"}
                    </span>

                    <small>
                      {fechaPeru(
                        item.fecha,
                      )}
                      {" · "}
                      {item.area}
                      {" · "}
                      {
                        item
                          .almacen_codigo
                      }
                    </small>
                  </div>

                  <div className="conta-queue-state">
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

                    <small>
                      {
                        item
                          .antiguedad_dias
                      }{" "}
                      días
                    </small>
                  </div>

                  <strong className="conta-queue-amount">
                    {dinero(
                      item.costo_total,
                    )}
                  </strong>

                  <button
                    type="button"
                    className="conta-queue-action"
                    onClick={() =>
                      onSeleccionarCompra?.(
                        item,
                      )
                    }
                  >
                    {textoAccion(
                      item
                        .estado_documental,
                    )}
                  </button>
                </div>
              ))
            )}
          </div>
        </article>

        <div className="conta-side-summary">
          <article className="conta-card">
            <div className="conta-card-title">
              <div>
                <strong>
                  Proveedores
                </strong>

                <span>
                  Top por monto listado
                </span>
              </div>
            </div>

            <div className="conta-provider-list">
              {proveedores.length === 0 ? (
                <div className="conta-empty">
                  Sin datos.
                </div>
              ) : (
                proveedores.map(
                  (proveedor) => (
                    <div
                      className="conta-provider-row"
                      key={
                        proveedor.nombre
                      }
                    >
                      <div>
                        <strong>
                          {
                            proveedor
                              .nombre
                          }
                        </strong>

                        <small>
                          {
                            proveedor
                              .cantidad
                          }{" "}
                          compras
                          {" · "}
                          {
                            proveedor
                              .pendientes
                          }{" "}
                          pendientes
                          {" · "}
                          {
                            proveedor
                              .observadas
                          }{" "}
                          observadas
                        </small>
                      </div>

                      <strong>
                        {dinero(
                          proveedor.monto,
                        )}
                      </strong>
                    </div>
                  ),
                )
              )}
            </div>
          </article>

          <article className="conta-card">
            <div className="conta-card-title">
              <div>
                <strong>
                  {"Resumen por área"}
                </strong>

                <span>
                  Compras y monto documental
                </span>
              </div>
            </div>

            <div className="conta-area-list">
              {areas.map((areaItem) => (
                <div
                  className="conta-area-row"
                  key={areaItem.nombre}
                >
                  <div>
                    <strong>
                      {areaItem.nombre}
                    </strong>

                    <small>
                      {areaItem.cantidad} compras
                      {" · "}
                      {areaItem.porRevisar} por revisar
                    </small>
                  </div>

                  <strong>
                    {dinero(
                      areaItem.monto,
                    )}
                  </strong>
                </div>
              ))}
            </div>
          </article>
        </div>
      </div>
    </section>
  );
}
