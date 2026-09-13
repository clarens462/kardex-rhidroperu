import {
  IconAgregar,
  IconBuscar,
  IconCerrar,
  IconEditar,
} from "../ui/iconBank";

import {
  useEffect,
  useMemo,
  useState,
} from "react";

import type {
  FormEvent,
} from "react";

import {
  cambiarEstadoProyecto,
  crearProyecto,
  editarNombreProyecto,
  listarProyectos,
} from "../api/proyectos";

import type {
  Proyecto,
} from "../types/proyecto";

import "./ProyectosModal.css";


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

  return "No se pudo completar la operación.";
}


interface Props {
  abierto: boolean;
  onCerrar: () => void;
  onCambio?: (
    proyecto?: Proyecto,
  ) => void;
}


export function ProyectosModal({
  abierto,
  onCerrar,
  onCambio,
}: Props) {
  const [
    proyectos,
    setProyectos,
  ] = useState<Proyecto[]>([]);

  const [
    busqueda,
    setBusqueda,
  ] = useState("");

  const [
    nombreNuevo,
    setNombreNuevo,
  ] = useState("");

  const [
    cargando,
    setCargando,
  ] = useState(false);

  const [
    guardando,
    setGuardando,
  ] = useState(false);

  const [
    cambiandoId,
    setCambiandoId,
  ] = useState<number | null>(
    null,
  );

  const [
    editandoId,
    setEditandoId,
  ] = useState<number | null>(
    null,
  );

  const [
    nombreEdicion,
    setNombreEdicion,
  ] = useState("");

  const [
    guardandoEdicion,
    setGuardandoEdicion,
  ] = useState(false);

  const [
    error,
    setError,
  ] = useState<string | null>(
    null,
  );

  const [
    mensaje,
    setMensaje,
  ] = useState<string | null>(
    null,
  );


  const cargar = async () => {
    setCargando(true);
    setError(null);

    try {
      const respuesta =
        await listarProyectos();

      setProyectos(respuesta);
    } catch (e) {
      setError(
        obtenerMensajeError(e),
      );
    } finally {
      setCargando(false);
    }
  };


  useEffect(() => {
    if (!abierto) {
      return;
    }

    setBusqueda("");
    setNombreNuevo("");
    setEditandoId(null);
    setNombreEdicion("");
    setMensaje(null);
    setError(null);

    void cargar();
  }, [abierto]);


  const proyectosFiltrados =
    useMemo(
      () => {
        const texto =
          busqueda
            .trim()
            .toLocaleLowerCase(
              "es-PE",
            );

        if (!texto) {
          return proyectos;
        }

        return proyectos.filter(
          (proyecto) =>
            proyecto.nombre
              .toLocaleLowerCase(
                "es-PE",
              )
              .includes(texto),
        );
      },
      [
        proyectos,
        busqueda,
      ],
    );


  if (!abierto) {
    return null;
  }


  const registrar = async (
    event: FormEvent,
  ) => {
    event.preventDefault();

    const nombre =
      nombreNuevo
        .trim()
        .replace(/\s+/g, " ");

    if (nombre.length < 2) {
      setError(
        "Ingresa el nombre del proyecto.",
      );
      return;
    }

    setGuardando(true);
    setError(null);
    setMensaje(null);

    try {
      const proyecto =
        await crearProyecto({
          nombre,
        });

      setProyectos(
        (actuales) =>
          [
            ...actuales,
            proyecto,
          ].sort(
            (a, b) =>
              a.nombre.localeCompare(
                b.nombre,
                "es",
              ),
          ),
      );

      setNombreNuevo("");

      setMensaje(
        "Proyecto creado correctamente.",
      );

      onCambio?.(proyecto);
    } catch (e) {
      setError(
        obtenerMensajeError(e),
      );
    } finally {
      setGuardando(false);
    }
  };


  const iniciarEdicion = (
    proyecto: Proyecto,
  ) => {
    setEditandoId(
      proyecto.id,
    );

    setNombreEdicion(
      proyecto.nombre,
    );

    setError(null);
    setMensaje(null);
  };


  const cancelarEdicion = () => {
    setEditandoId(null);
    setNombreEdicion("");
  };


  const guardarNombre = async (
    proyecto: Proyecto,
  ) => {
    const nombre =
      nombreEdicion
        .trim()
        .replace(/\s+/g, " ");

    if (nombre.length < 2) {
      setError(
        "Ingresa un nombre de proyecto válido.",
      );
      return;
    }

    setGuardandoEdicion(true);
    setError(null);
    setMensaje(null);

    try {
      const actualizado =
        await editarNombreProyecto(
          proyecto.id,
          nombre,
        );

      setProyectos(
        (actuales) =>
          actuales
            .map(
              (item) =>
                item.id ===
                actualizado.id
                  ? actualizado
                  : item,
            )
            .sort(
              (a, b) =>
                a.nombre.localeCompare(
                  b.nombre,
                  "es",
                ),
            ),
      );

      setEditandoId(null);
      setNombreEdicion("");

      setMensaje(
        "Nombre del proyecto actualizado correctamente.",
      );

      onCambio?.(
        actualizado,
      );
    } catch (e) {
      setError(
        obtenerMensajeError(e),
      );
    } finally {
      setGuardandoEdicion(false);
    }
  };


  const cambiarEstado = async (
    proyecto: Proyecto,
  ) => {
    const activar =
      proyecto.estado
        .trim()
        .toUpperCase() !==
      "ACTIVO";

    setCambiandoId(
      proyecto.id,
    );

    setError(null);
    setMensaje(null);

    try {
      const actualizado =
        await cambiarEstadoProyecto(
          proyecto.id,
          activar,
        );

      setProyectos(
        (actuales) =>
          actuales.map(
            (item) =>
              item.id ===
              actualizado.id
                ? actualizado
                : item,
          ),
      );

      setMensaje(
        activar
          ? "Proyecto activado correctamente."
          : "Proyecto desactivado correctamente.",
      );

      onCambio?.(
        actualizado,
      );
    } catch (e) {
      setError(
        obtenerMensajeError(e),
      );
    } finally {
      setCambiandoId(null);
    }
  };


  return (
    <div
      className="proyectos-modal-backdrop"
      onMouseDown={onCerrar}
    >
      <section
        className="proyectos-modal"
        role="dialog"
        aria-modal="true"
        aria-label="Administrar proyectos"
        onMouseDown={(event) =>
          event.stopPropagation()
        }
      >
        <header className="proyectos-modal-header">
          <div>
            <strong>
              Administrar proyectos
            </strong>

            <span>
              Crea, corrige nombres y
              controla si los proyectos
              están disponibles para
              nuevas operaciones.
            </span>
          </div>

          <button
            type="button"
            className="proyectos-modal-close"
            onClick={onCerrar}
            aria-label="Cerrar"
          >
            <IconCerrar size={19} />
          </button>
        </header>

        <form
          className="proyectos-create"
          onSubmit={registrar}
        >
          <div>
            <span>
              Nuevo proyecto
            </span>

            <input
              type="text"
              value={nombreNuevo}
              maxLength={200}
              onChange={(event) =>
                setNombreNuevo(
                  event.target.value,
                )
              }
              placeholder="Nombre del proyecto"
            />
          </div>

          <button
            type="submit"
            disabled={guardando}
          >
            <IconAgregar size={16} />

            {guardando
              ? "Guardando..."
              : "Agregar proyecto"}
          </button>
        </form>

        {error && (
          <div className="proyectos-alert error">
            {error}
          </div>
        )}

        {mensaje && (
          <div className="proyectos-alert success">
            {mensaje}
          </div>
        )}

        <div className="proyectos-search">
          <IconBuscar size={17} />

          <input
            type="search"
            value={busqueda}
            onChange={(event) =>
              setBusqueda(
                event.target.value,
              )
            }
            placeholder="Buscar proyecto"
          />
        </div>

        <div className="proyectos-list-header">
          <span>Proyecto</span>
          <span>Estado</span>
          <span>Acciones</span>
        </div>

        <div className="proyectos-list">
          {cargando ? (
            <div className="proyectos-empty">
              Cargando proyectos...
            </div>
          ) : proyectosFiltrados.length ===
            0 ? (
            <div className="proyectos-empty">
              No hay proyectos para mostrar.
            </div>
          ) : (
            proyectosFiltrados.map(
              (proyecto) => {
                const activo =
                  proyecto.estado
                    .trim()
                    .toUpperCase() ===
                  "ACTIVO";

                const editando =
                  editandoId ===
                  proyecto.id;

                return (
                  <div
                    className="proyectos-row"
                    key={proyecto.id}
                  >
                    <div className="proyectos-name">
                      {editando ? (
                        <input
                          autoFocus
                          className="proyecto-edit-input"
                          type="text"
                          value={nombreEdicion}
                          maxLength={200}
                          onChange={(event) =>
                            setNombreEdicion(
                              event.target.value,
                            )
                          }
                          onKeyDown={(event) => {
                            if (
                              event.key ===
                              "Enter"
                            ) {
                              event.preventDefault();

                              void guardarNombre(
                                proyecto,
                              );
                            }

                            if (
                              event.key ===
                              "Escape"
                            ) {
                              cancelarEdicion();
                            }
                          }}
                        />
                      ) : (
                        <strong>
                          {proyecto.nombre}
                        </strong>
                      )}

                      <small>
                        ID {proyecto.id}
                      </small>
                    </div>

                    <span
                      className={
                        activo
                          ? "proyecto-status activo"
                          : "proyecto-status inactivo"
                      }
                    >
                      {activo
                        ? "ACTIVO"
                        : "INACTIVO"}
                    </span>

                    <div className="proyecto-actions">
                      {editando ? (
                        <>
                          <button
                            type="button"
                            className="proyecto-action guardar"
                            disabled={
                              guardandoEdicion
                            }
                            onClick={() =>
                              void guardarNombre(
                                proyecto,
                              )
                            }
                          >
                            {guardandoEdicion
                              ? "Guardando..."
                              : "Guardar"}
                          </button>

                          <button
                            type="button"
                            className="proyecto-action cancelar"
                            disabled={
                              guardandoEdicion
                            }
                            onClick={
                              cancelarEdicion
                            }
                          >
                            Cancelar
                          </button>
                        </>
                      ) : (
                        <>
                          <button
                            type="button"
                            className="proyecto-action editar"
                            onClick={() =>
                              iniciarEdicion(
                                proyecto,
                              )
                            }
                          >
                            <IconEditar size={12} />
                            Editar
                          </button>

                          <button
                            type="button"
                            className={
                              activo
                                ? "proyecto-toggle desactivar"
                                : "proyecto-toggle activar"
                            }
                            disabled={
                              cambiandoId ===
                              proyecto.id
                            }
                            onClick={() =>
                              void cambiarEstado(
                                proyecto,
                              )
                            }
                          >
                            {cambiandoId ===
                            proyecto.id
                              ? "Procesando..."
                              : activo
                                ? "Desactivar"
                                : "Activar"}
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                );
              },
            )
          )}
        </div>

        <footer className="proyectos-modal-footer">
          <span>
            Editar o desactivar un proyecto
            no elimina su historial.
          </span>

          <button
            type="button"
            onClick={onCerrar}
          >
            Cerrar
          </button>
        </footer>
      </section>
    </div>
  );
}
