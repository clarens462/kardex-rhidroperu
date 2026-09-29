import { useEffect, useState } from "react";

import {
  obtenerRequerimientos,
} from "../../api/requerimientos";

import {
  obtenerCotizacionesRequerimiento,
  enviarCotizacionesRevision,
  aprobarCotizacionPago,
} from "../../api/cotizaciones";

import type {
  RequerimientoResumen,
} from "../../types/requerimiento";

import type {
  Cotizacion,
} from "../../types/cotizacion";


import {
  NuevaCotizacion,
} from "./NuevaCotizacion";


import "./Cotizaciones.css";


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


interface CotizacionesProps {

  onSeleccionarCotizacion?: (
    cotizacion: Cotizacion,
  ) => void;
  onCotizacionesCargadas?: (
    items: Cotizacion[],
  ) => void;
}


export function Cotizaciones(
  {
    onCotizacionesCargadas,
    onSeleccionarCotizacion,
  }: CotizacionesProps,
) {

  const [
    requerimientos,
    setRequerimientos,
  ] = useState<RequerimientoResumen[]>([]);


  const [
    requerimientoId,
    setRequerimientoId,
  ] = useState<number | null>(null);


  const [
    cotizaciones,
    setCotizaciones,
  ] = useState<Cotizacion[]>([]);


  const [
    cargando,
    setCargando,
  ] = useState(false);


  const [
    mostrarNuevaCotizacion,
    setMostrarNuevaCotizacion,
  ] = useState(false);


  const [
    mensajeAccion,
    setMensajeAccion,
  ] = useState<{
    tipo: "success" | "error";
    texto: string;
  } | null>(null);


  useEffect(() => {

    void cargarRequerimientos();

  }, []);



  async function cargarRequerimientos() {

    try {

      const respuesta =
        await obtenerRequerimientos();


      setRequerimientos(
        respuesta.items,
      );


      if (respuesta.items.length > 0) {

        setRequerimientoId(
          respuesta.items[0].id,
        );

      }

    } catch {

      setRequerimientos([]);

    }

  }



  useEffect(() => {

    if (!requerimientoId) {
      setCotizaciones([]);
      return;
    }


    void cargarCotizaciones();

  }, [
    requerimientoId,
    onCotizacionesCargadas,
  ]);



  async function aprobarPago(
    cotizacionId: number,
  ) {

    try {

      await aprobarCotizacionPago(
        cotizacionId,
      );


      await cargarCotizaciones();


      setMensajeAccion({
        tipo: "success",
        texto: "Cotización aprobada para pago correctamente.",
      });


    } catch {

      setMensajeAccion({
        tipo: "error",
        texto: "No se pudo aprobar el pago de la cotización.",
      });

    }

  }



  async function cargarCotizaciones() {

    setCargando(true);

    try {

      const respuesta =
        await obtenerCotizacionesRequerimiento(
          requerimientoId!,
        );


      setCotizaciones(
        respuesta.items,
      );


      onCotizacionesCargadas?.(
        respuesta.items,
      );


    } catch {

      setCotizaciones([]);

    } finally {

      setCargando(false);

    }

  }



  return (

    <section className="cotizaciones-card">


      <div className="cotizaciones-header">

        <div>

          <h2>
            Cotizaciones
          </h2>

          <p>
            Gestiona propuestas económicas y aprobación de proveedores.
          </p>

        </div>

        <button
          type="button"
          className="cotizaciones-primary-button"
          onClick={() =>
            setMostrarNuevaCotizacion(
              !mostrarNuevaCotizacion,
            )
          }
        >
          + Nueva cotización
        </button>

      </div>


      {
        mostrarNuevaCotizacion &&
        requerimientoId && (

          <NuevaCotizacion
            requerimientoId={
              requerimientoId
            }
            onCreada={() => {
              setMostrarNuevaCotizacion(
                false,
              );

              void cargarCotizaciones();
            }}
          />

        )
      }



      {
        mensajeAccion && (

          <div
            className={
              mensajeAccion.tipo === "success"
                ? "cotizaciones-feedback cotizaciones-feedback-success"
                : "cotizaciones-feedback cotizaciones-feedback-error"
            }
          >
            {mensajeAccion.texto}
          </div>

        )
      }



      <div className="cotizaciones-requerimiento-card">

        <div className="cotizaciones-requerimiento-title">
          Requerimiento activo
        </div>


        <div className="cotizaciones-selector">

          <label>

          <span>
            Requerimiento
          </span>


          <select

            value={
              requerimientoId ?? ""
            }

            onChange={
              (event) =>
                setRequerimientoId(
                  Number(event.target.value),
                )
            }

          >

            {
              requerimientos.map(
                (item) => (

                  <option
                    key={item.id}
                    value={item.id}
                  >
                    {item.codigo}
                  </option>

                ),
              )
            }

          </select>

        </label>

        </div>

      </div>



      {
        cargando ? (

          <div className="compras-empty">
            Cargando cotizaciones...
          </div>


        ) : cotizaciones.length === 0 ? (

          <div className="compras-empty">
            No existen cotizaciones registradas.
          </div>


        ) : (

          <div className="cotizaciones-table-wrapper">


            <table className="cotizaciones-table">

              <thead>

                <tr>

                  <th>
                    Proveedor
                  </th>

                  <th>
                    Cotización
                  </th>

                  <th>
                    Fecha emisión
                  </th>

                  <th>
                    Prioridad
                  </th>

                  <th>
                    Estado
                  </th>

                  <th>
                    Importe
                  </th>
                  <th>
                    Acciones
                  </th>

                </tr>

              </thead>


              <tbody>

                {
                  cotizaciones.map(
                    (item) => (

                      <tr
                        key={item.id}
                      >

                        <td>
                          {item.proveedor}
                        </td>


                        <td>
                          {
                            item.numero
                            ?? "-"
                          }
                        </td>


                        <td>
                          {item.fecha}
                        </td>


                        <td>
                          {item.prioridad}
                        </td>


                        <td>

                          <span
                            className={
                              item.estado === "EN_COTIZACION"
                                ? "cotizacion-badge cotizacion-badge-cotizacion"
                                :
                              item.estado === "PENDIENTE_APROBACION"
                                ? "cotizacion-badge cotizacion-badge-pendiente"
                                :
                              item.estado === "APROBADO_PAGO"
                                ? "cotizacion-badge cotizacion-badge-aprobado"
                                :
                              item.estado === "PAGADA"
                                ? "cotizacion-badge cotizacion-badge-pagado"
                                :
                                "cotizacion-badge"
                            }
                          >
                            {item.estado}
                          </span>

                        </td>


                        <td>
                          {
                            dinero(
                              item.importe_total,
                            )
                          }
                        </td>



                        <td>

                          <div className="cotizaciones-actions-cell">

                          {
                            item.estado === "EN_COTIZACION" && (

                              <button
                                type="button"
                                className="
                                  cotizaciones-action-button
                                  cotizaciones-action-secondary
                                "
                                onClick={
                                  async () => {

                                    await enviarCotizacionesRevision(
                                      requerimientoId!,
                                    );


                                    setMensajeAccion({
                                      tipo: "success",
                                      texto: "Cotizaciones enviadas a revisión correctamente.",
                                    });


                                    await cargarCotizaciones();

                                  }
                                }
                              >
                                Enviar revisión
                              </button>

                            )
                          }



                          {
                            item.estado === "PENDIENTE_APROBACION" && (

                              <button
                                type="button"
                                className="
                                  cotizaciones-action-button
                                  cotizaciones-action-warning
                                "
                                onClick={() =>
                                  void aprobarPago(
                                    item.id,
                                  )
                                }
                              >
                                Aprobar pago
                              </button>

                            )
                          }



                          {
                            item.estado === "APROBADO_PAGO" &&
                            onSeleccionarCotizacion && (

                              <button
                                type="button"
                                className="
                                  cotizaciones-action-button
                                  cotizaciones-action-primary
                                "
                                onClick={() =>
                                  onSeleccionarCotizacion(
                                    item,
                                  )
                                }
                              >
                                Usar para OC
                              </button>

                            )
                          }

                          </div>

                        </td>



                      </tr>

                    ),
                  )
                }

              </tbody>

            </table>


          </div>

        )
      }


    </section>

  );

}
