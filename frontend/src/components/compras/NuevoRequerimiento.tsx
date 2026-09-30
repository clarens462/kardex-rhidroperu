
import {
  useEffect,
  useState,
} from "react";

import {
  obtenerCatalogosRequerimiento,
  buscarProductosRequerimiento,
  crearRequerimiento,
} from "../../api/requerimientos";

import {
  obtenerProyectos,
} from "../../api/proyectos";

import {
  IconBuscar,
  IconEliminar
} from "../../ui/iconBank";

import "./NuevoRequerimiento.css";


interface Props {
  onGuardado: () => void;
}


interface DetalleRequerimiento {
  producto_id: number;
  codigo: string;
  descripcion: string;
  unidad: string;
  cantidad: number;
}


export function NuevoRequerimiento(
  {
    onGuardado,
  }: Props,
) {

  const [
    catalogos,
    setCatalogos,
  ] = useState<any[]>([]);


  const [
    proyectos,
    setProyectos,
  ] = useState<any[]>([]);


  const [
    area,
    setArea,
  ] = useState("");


  const [
    almacen,
    setAlmacen,
  ] = useState("");


  const [
    proyecto,
    setProyecto,
  ] = useState<number | null>(null);


  const [
    fecha,
    setFecha,
  ] = useState(
    new Date().toISOString().slice(0, 10),
  );


  const [
    observacion,
    setObservacion,
  ] = useState("");


  const [
    buscar,
    setBuscar,
  ] = useState("");


  const [
    productos,
    setProductos,
  ] = useState<any[]>([]);


  const [
    detalles,
    setDetalles,
  ] = useState<DetalleRequerimiento[]>([]);


  const [
    buscando,
    setBuscando,
  ] = useState(false);


  useEffect(() => {

    void cargarCatalogos();

  }, []);


  async function cargarCatalogos() {

    const catalogosRespuesta =
      await obtenerCatalogosRequerimiento();

    setCatalogos(
      catalogosRespuesta.areas ?? [],
    );


    const proyectosRespuesta =
      await obtenerProyectos();

    setProyectos(
      proyectosRespuesta ?? [],
    );

  }


  /*
   * Mismo patrón de Entregas:
   *
   * 1. Área + almacén seleccionados
   * 2. Carga inicial con búsqueda vacía
   * 3. Al escribir, vuelve a consultar
   * 4. Debounce de 250 ms
   */

  useEffect(() => {

    if (
      !area ||
      !almacen
    ) {

      setProductos([]);

      setBuscando(false);

      return;

    }


    let cancelado = false;


    const temporizador =
      window.setTimeout(
        async () => {

          if (!cancelado) {
            setBuscando(true);
          }


          try {

            const resultado =
              await buscarProductosRequerimiento(
                area,
                almacen,
                buscar.trim(),
              );


            if (!cancelado) {

              setProductos(
                resultado ?? [],
              );

            }

          } catch {

            if (!cancelado) {

              setProductos([]);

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

  }, [
    area,
    almacen,
    buscar,
  ]);


  function cambiarArea(
    valor: string,
  ) {

    setArea(valor);

    setAlmacen("");

    setBuscar("");

    setProductos([]);

    setDetalles([]);

  }


  function cambiarAlmacen(
    valor: string,
  ) {

    setAlmacen(valor);

    setBuscar("");

    setDetalles([]);

  }


  function agregarProducto(
    producto: any,
  ) {

    const existe =
      detalles.some(
        (detalle) =>
          detalle.producto_id ===
          producto.id,
      );


    if (existe) {

      return;

    }


    setDetalles(
      (actuales) => [
        ...actuales,
        {
          producto_id: producto.id,
          codigo: producto.codigo,
          descripcion: producto.descripcion,
          unidad: producto.unidad,
          cantidad: 1,
        },
      ],
    );

  }


  function cambiarCantidad(
    indice: number,
    cantidad: number,
  ) {

    setDetalles(
      (actuales) =>
        actuales.map(
          (detalle, posicion) =>
            posicion === indice
              ? {
                  ...detalle,
                  cantidad,
                }
              : detalle,
        ),
    );

  }


  function eliminarDetalle(
    productoId: number,
  ) {

    setDetalles(
      (actuales) =>
        actuales.filter(
          (detalle) =>
            detalle.producto_id !==
            productoId,
        ),
    );

  }


  async function guardar() {

    if (
      !area ||
      !almacen ||
      detalles.length === 0
    ) {

      return;

    }


    await crearRequerimiento({

      area_codigo: area,

      almacen_codigo: almacen,

      fecha,

      proyecto_id: proyecto,

      obra_frente: null,

      observacion,

      detalles:
        detalles.map(
          (detalle) => ({
            producto_id:
              detalle.producto_id,

            cantidad:
              detalle.cantidad,
          }),
        ),

    });


    onGuardado();

  }


  const almacenes =
    catalogos.find(
      (item: any) =>
        item.codigo === area,
    )?.almacenes ?? [];


  const puedeGuardar =
    Boolean(
      area &&
      almacen &&
      detalles.length > 0 &&
      detalles.every(
        (detalle) =>
          detalle.cantidad > 0,
      ),
    );


  return (

    <div
      className="nuevo-requerimiento-card"
    >

      <div className="nuevo-header">

        <div>

          <h3>
            Nuevo requerimiento
          </h3>

          <p>
            Registra una solicitud interna
            de productos.
          </p>

        </div>

      </div>


      <section className="nuevo-card">

        <div className="nuevo-section-title">

          <div>

            <strong>
              Datos del requerimiento
            </strong>

            <span>
              Define el área, almacén,
              proyecto y fecha.
            </span>

          </div>

        </div>


        <div className="nuevo-grid">


          <label>

            <span>
              Área
            </span>

            <select
              value={area}
              onChange={
                (event) =>
                  cambiarArea(
                    event.target.value,
                  )
              }
            >

              <option value="">
                Seleccione
              </option>


              {
                catalogos.map(
                  (item: any) => (

                    <option
                      key={item.codigo}
                      value={item.codigo}
                    >
                      {item.nombre}
                    </option>

                  ),
                )
              }

            </select>

          </label>


          <label>

            <span>
              Almacén
            </span>

            <select
              value={almacen}
              onChange={
                (event) =>
                  cambiarAlmacen(
                    event.target.value,
                  )
              }
              disabled={!area}
            >

              <option value="">
                Seleccione
              </option>


              {
                almacenes.map(
                  (item: any) => (

                    <option
                      key={item.codigo}
                      value={item.codigo}
                    >
                      {item.nombre}
                    </option>

                  ),
                )
              }

            </select>

          </label>


          <label>

            <span>
              Proyecto
            </span>

            <select
              value={
                proyecto ?? ""
              }
              onChange={
                (event) => {

                  const valor =
                    event.target.value;

                  setProyecto(
                    valor
                      ? Number(valor)
                      : null,
                  );

                }
              }
            >

              <option value="">
                Sin proyecto
              </option>


              {
                proyectos.map(
                  (item: any) => (

                    <option
                      key={item.id}
                      value={item.id}
                    >
                      {item.nombre}
                    </option>

                  ),
                )
              }

            </select>

          </label>


          <label>

            <span>
              Fecha
            </span>

            <input
              type="date"
              value={fecha}
              onChange={
                (event) =>
                  setFecha(
                    event.target.value,
                  )
              }
            />

          </label>





        </div>

      </section>


      <section className="nuevo-card">

        <div className="nuevo-section-title">

          <div>

            <strong>
              Buscar productos
            </strong>

            <span>
              Selecciona productos del
              almacén para agregarlos.
            </span>

          </div>

        </div>


        <div className="requerimientos-search">

          <IconBuscar size={18} />


          <input
            type="search"
            value={buscar}
            onChange={
              (event) =>
                setBuscar(
                  event.target.value,
                )
            }
            disabled={
              !area ||
              !almacen
            }
            placeholder={
              area && almacen
                ? "Buscar por código, descripción o marca"
                : "Seleccione área y almacén para cargar productos"
            }
          />


          {
            buscando && (

              <span
                className="requerimientos-search-status"
              >
                Buscando...
              </span>

            )
          }

        </div>


        {
          !area || !almacen ? (

            <div className="requerimientos-empty">

              Seleccione un área y un almacén
              para cargar los productos.

            </div>

          ) : productos.length === 0 && !buscando ? (

            <div className="requerimientos-empty">

              No se encontraron productos
              para el contexto seleccionado.

            </div>

          ) : (

            <div
              className="requerimientos-product-list"
            >

              {
                productos.map(
                  (producto: any) => {

                    const agregado =
                      detalles.some(
                        (detalle) =>
                          detalle.producto_id ===
                          producto.id,
                      );


                    return (

                      <button
                        type="button"
                        key={producto.id}
                        className={
                          "requerimientos-product " +
                          (
                            agregado
                              ? "selected"
                              : ""
                          )
                        }
                        disabled={agregado}
                        onClick={
                          () =>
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
                            {
                              producto.marca ||
                              "Sin marca"
                            }
                            {" · "}
                            {producto.unidad}
                          </small>

                        </div>


                        <span
                          className="requerimientos-product-add"
                        >
                          +
                        </span>

                      </button>

                    );

                  },
                )
              }

            </div>

          )
        }

      </section>


      <section className="nuevo-card">

        <div className="nuevo-section-title">

          <div>

            <strong>
              Productos solicitados
            </strong>

            <span>
              {detalles.length}
              {" producto(s)"}
            </span>

          </div>

        </div>


        {
          detalles.length === 0 ? (

            <div className="requerimientos-empty">

              Aún no has agregado productos
              al requerimiento.

            </div>

          ) : (

            <div className="requerimientos-lines">

              <div className="requerimientos-lines-head">

                <span>
                  Producto
                </span>

                <span>
                  Unidad
                </span>

                <span>
                  Cantidad
                </span>

                <span>
                </span>

              </div>


              {
                detalles.map(
                  (
                    detalle,
                    indice,
                  ) => (

                    <div
                      className="requerimientos-line"
                      key={
                        detalle.producto_id
                      }
                    >

                      <div>

                        <strong>
                          {detalle.codigo}
                        </strong>

                        <span>
                          {detalle.descripcion}
                        </span>

                      </div>


                      <span>
                        {detalle.unidad}
                      </span>


                      <input
                        type="number"
                        min="0.0001"
                        step="0.0001"
                        value={
                          detalle.cantidad
                        }
                        onChange={
                          (event) =>
                            cambiarCantidad(
                              indice,
                              Number(
                                event.target.value,
                              ),
                            )
                        }
                      />


                      <button
                        type="button"
                        className="requerimientos-line-remove"
                        onClick={
                          () =>
                            eliminarDetalle(
                              detalle.producto_id,
                            )
                        }
                        aria-label={
                          "Eliminar " +
                          detalle.descripcion
                        }
                      >
                        <IconEliminar size={18} />
                      </button>

                    </div>

                  ),
                )
              }

            </div>

          )
        }

      </section>


      

      <label className="nuevo-full">

                  <span>
                    Observación
                  </span>

                  <textarea
                    value={observacion}
                    onChange={
                      (event) =>
                        setObservacion(
                          event.target.value,
                        )
                    }
                    placeholder="Ingrese una observación opcional"
                  />

                </label>

<div className="nuevo-actions">

        <button
          type="button"
          className="nuevo-guardar"
          disabled={!puedeGuardar}
          onClick={guardar}
        >
          Guardar requerimiento
        </button>

      </div>


    </div>

  );

}

