import {
  useEffect,
  useState,
} from "react";


import {
  crearOrdenCompra,
  obtenerOrdenesCompraCotizacion,
} from "../../api/ordenesCompra";


import {
  obtenerCotizacion,
} from "../../api/cotizaciones";


import type {
  OrdenCompra,
} from "../../types/ordenCompra";


import "./OrdenesCompra.css";



interface OrdenesCompraProps {

  cotizaciones: {
    id: number;
    numero: string | null;
    proveedor: string;
  }[];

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



export function OrdenesCompra(
  {
    cotizaciones,
  }: OrdenesCompraProps,
) {


  const [
    cotizacionId,
    setCotizacionId,
  ] = useState<number | null>(null);



  const [
    ordenes,
    setOrdenes,
  ] = useState<OrdenCompra[]>([]);



  const [
    cargando,
    setCargando,
  ] = useState(false);



  const [
    generando,
    setGenerando,
  ] = useState(false);


  const [
    mensaje,
    setMensaje,
  ] = useState<{
    tipo: "success" | "error";
    texto: string;
  } | null>(null);



  useEffect(() => {

    if (cotizaciones.length > 0) {

      setCotizacionId(
        cotizaciones[0].id,
      );

    }

  }, [cotizaciones]);



  useEffect(() => {

    if (!cotizacionId) {

      setOrdenes([]);

      return;

    }


    void cargarOrdenes();

  }, [cotizacionId]);



  async function cargarOrdenes() {

    setCargando(true);


    try {

      const respuesta =
        await obtenerOrdenesCompraCotizacion(
          cotizacionId!,
        );


      setOrdenes(
        respuesta.items,
      );


    } catch {

      setOrdenes([]);

    } finally {

      setCargando(false);

    }

  }



  async function generarOrden() {

    console.log(
      "GENERAR_OC_CLICK",
      cotizacionId,
    );

    if (!cotizacionId) {
      console.log(
        "SIN_COTIZACION_ID",
      );
      return;
    }


    setGenerando(true);


    try {

      console.log(
        "ENVIANDO_OC",
        cotizacionId,
      );


      const cotizacion =
        await obtenerCotizacion(
          cotizacionId,
        );


      const detalles =
        cotizacion.detalles.map(
          (detalle: any) => ({
            cotizacion_detalle_id:
              detalle.id,

            cantidad:
              Number(
                detalle.cantidad_cotizada,
              ),

            descripcion:
              detalle.descripcion,
          }),
        );


      await crearOrdenCompra(
        cotizacionId,
        {
          fecha_emision:
            new Date()
              .toISOString()
              .slice(0, 10),

          igv_porcentaje: 18,

          datos_pdf: {},

          detalles,
        },
      );


      console.log(
        "OC_CREADA",
      );


      await cargarOrdenes();


      setMensaje({
        tipo: "success",
        texto: "Orden de compra creada correctamente.",
      });


    } catch {


      setMensaje({
        tipo: "error",
        texto: "No se pudo generar la orden de compra.",
      });


    } finally {

      setGenerando(false);

    }

  }



  return (

    <section className="ordenes-compra-card">


      <div className="ordenes-compra-header">

        <div>

          <h2>
            Órdenes de compra
          </h2>


          <p>
            Seguimiento de órdenes generadas.
          </p>

        </div>

      </div>



      <div className="ordenes-selector">

        <label>

          <span>
            Cotización
          </span>


          <select

            value={
              cotizacionId ?? ""
            }

            onChange={
              (event) =>
                setCotizacionId(
                  Number(event.target.value),
                )
            }

          >

            {
              cotizaciones.map(
                (item) => (

                  <option
                    key={item.id}
                    value={item.id}
                  >
                    {
                      item.numero
                      ?? `Cotización #${item.id}`
                    }
                    {" - "}
                    {item.proveedor}
                  </option>

                ),
              )
            }

          </select>


        </label>


        <button

          type="button"

          onClick={() =>
            void generarOrden()
          }

          disabled={
            generando ||
            !cotizacionId
          }

        >
          {
            generando
            ? "Generando..."
            : "Generar orden"
          }

        </button>


      </div>



      {
        mensaje && (

          <div
            className={
              mensaje.tipo === "success"
                ? "ordenes-compra-feedback ordenes-compra-feedback-success"
                : "ordenes-compra-feedback ordenes-compra-feedback-error"
            }
          >
            {mensaje.texto}
          </div>

        )
      }



      {
        cargando ? (

          <div className="compras-empty">
            Cargando órdenes...
          </div>


        ) : ordenes.length === 0 ? (

          <div className="compras-empty">
            No existen órdenes generadas.
          </div>


        ) : (

          <div className="ordenes-compra-table-wrapper">


            <table className="ordenes-compra-table">


              <thead>

                <tr>

                  <th>
                    Código
                  </th>

                  <th>
                    Proveedor
                  </th>

                  <th>
                    Fecha
                  </th>

                  <th>
                    Estado
                  </th>

                  <th>
                    Total
                  </th>

                  <th>
                    Acción
                  </th>

                </tr>

              </thead>


              <tbody>

                {
                  ordenes.map(
                    (orden) => (

                      <tr
                        key={orden.id}
                      >

                        <td>
                          {orden.codigo}
                        </td>


                        <td>
                          {orden.proveedor}
                        </td>


                        <td>
                          {orden.fecha_emision}
                        </td>


                        <td>

                          <span
                            className={
                              orden.estado === "APROBADA" ||
                              orden.estado === "APROBADO"
                                ? "orden-compra-badge orden-compra-badge-aprobado"
                                :
                              orden.estado === "PENDIENTE_APROBACION"
                                ? "orden-compra-badge orden-compra-badge-pendiente"
                                :
                              orden.estado === "ACEPTADA_PROVEEDOR"
                                ? "orden-compra-badge orden-compra-badge-aceptado"
                                :
                                "orden-compra-badge"
                            }
                          >
                            {orden.estado}
                          </span>

                        </td>


                        <td>
                          {
                            dinero(
                              orden.total,
                            )
                          }
                        </td>


                        <td>

                          <button
                            type="button"
                            className="ordenes-compra-action-button"
                            onClick={() => {
                              console.log(
                                "VER_OC",
                                orden.id,
                              );
                            }}
                          >
                            Ver detalle
                          </button>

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
