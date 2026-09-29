import "./NuevaCotizacion.css";


import {
  useEffect,
  useState,
} from "react";

import {
  obtenerProveedoresCotizacion,
  crearCotizacion,
} from "../../api/cotizaciones";

import {
  obtenerRequerimiento,
} from "../../api/requerimientos";


interface Props {

  requerimientoId: number;

  onCreada?: () => void;

}



export function NuevaCotizacion(
  {
    requerimientoId,
    onCreada,
  }: Props,
) {


  const [
    proveedores,
    setProveedores,
  ] = useState<any[]>([]);


  const [
    proveedorId,
    setProveedorId,
  ] = useState("");


  const [
    detalles,
    setDetalles,
  ] = useState<any[]>([]);


  const [
    precios,
    setPrecios,
  ] = useState<Record<number,string>>({});


  const [
    numero,
    setNumero,
  ] = useState("");


  const [
    procesando,
    setProcesando,
  ] = useState(false);


  const [
    mensaje,
    setMensaje,
  ] = useState<{
    tipo: "success" | "error";
    texto: string;
  } | null>(null);



  useEffect(() => {

    void cargar();

  }, [requerimientoId]);



  async function cargar() {

    const [
      prov,
      req,
    ] = await Promise.all([
      obtenerProveedoresCotizacion(),
      obtenerRequerimiento(
        requerimientoId,
      ),
    ]);


    setProveedores(prov);

    setDetalles(
      req.detalles,
    );

  }



  async function guardar() {


    setMensaje(null);


    if (!proveedorId) {

      setMensaje({
        tipo: "error",
        texto: "Seleccione un proveedor.",
      });

      return;
    }


    if (!numero.trim()) {

      setMensaje({
        tipo: "error",
        texto: "Ingrese el número de cotización.",
      });

      return;
    }


    const faltanPrecios =
      detalles.some(
        (item) =>
          !precios[item.id] ||
          Number(precios[item.id]) <= 0,
      );


    if (faltanPrecios) {

      setMensaje({
        tipo: "error",
        texto: "Ingrese precio para todos los productos.",
      });

      return;
    }



    setProcesando(true);


    try {


      await crearCotizacion(
        requerimientoId,
        {

          proveedor_id:
            Number(proveedorId),

          numero,

          fecha:
            new Date()
            .toISOString()
            .slice(0,10),

          moneda:
            "PEN",

          prioridad:
            "NORMAL",


          detalles:
            detalles.map(
              (item) => ({

                requerimiento_detalle_id:
                  item.id,

                cantidad:
                  item.cantidad,

                precio_unitario:
                  Number(
                    precios[item.id],
                  ),

              }),
            ),

        },
      );


      setMensaje({
        tipo: "success",
        texto: "Cotización registrada correctamente.",
      });


      if (onCreada) {
        onCreada();
      }


    } catch {


      setMensaje({
        tipo: "error",
        texto: "No se pudo registrar la cotización.",
      });


    } finally {

      setProcesando(false);

    }

  }




  return (

    <section className="nueva-cotizacion-card">


      <div className="nueva-cotizacion-header">

        <h3>
          Nueva cotización
        </h3>

        <p>
          Registra la propuesta económica del proveedor
          para el requerimiento seleccionado.
        </p>

      </div>



      <div className="nueva-cotizacion-grid">


        <label className="nueva-cotizacion-field">

          <span>
            Proveedor
          </span>


          <select
            value={proveedorId}
            onChange={
              e =>
                setProveedorId(
                  e.target.value,
                )
            }
          >

            <option value="">
              Seleccionar proveedor
            </option>


            {
              proveedores.map(
                p => (

                  <option
                    key={p.id}
                    value={p.id}
                  >
                    {p.razon_social}
                  </option>

                ),
              )
            }

          </select>


        </label>




        <label className="nueva-cotizacion-field">

          <span>
            Número de cotización
          </span>


          <input

            value={numero}

            placeholder="Ejemplo: COT-001"

            onChange={
              e =>
                setNumero(
                  e.target.value,
                )
            }

          />

        </label>


      </div>



      <div className="nueva-cotizacion-section">

        <h4>
          Productos del requerimiento
        </h4>


        {
          detalles.map(
            item => (

              <div
                key={item.id}
                className="nueva-cotizacion-item"
              >


                <div className="nueva-cotizacion-producto">

                  {item.descripcion_snapshot}

                  <br />

                  <small>
                    Cantidad:
                    {" "}
                    {item.cantidad}
                  </small>

                </div>



                <input

                  placeholder="Precio unitario"

                  value={
                    precios[item.id] || ""
                  }


                  onChange={
                    e =>
                      setPrecios(
                        {
                          ...precios,

                          [item.id]:
                            e.target.value,

                        },
                      )
                  }

                />


              </div>

            ),
          )
        }


      </div>



      {
        mensaje && (

          <div
            className={
              mensaje.tipo === "success"
                ? "nueva-cotizacion-success"
                : "nueva-cotizacion-error"
            }
          >
            {mensaje.texto}
          </div>

        )
      }



      <div className="nueva-cotizacion-actions">


        <button

          type="button"

          disabled={procesando}

          onClick={
            () =>
              void guardar()
          }

        >

          {
            procesando
              ? "Registrando..."
              : "Registrar cotización"
          }

        </button>


      </div>


    </section>

  );

}
