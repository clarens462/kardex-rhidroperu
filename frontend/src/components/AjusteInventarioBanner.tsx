import { almacenesOperativos } from '../api/almacenes';
import type { AlmacenesOperativos } from '../api/almacenes';
import {
  useEffect,
  useState,
} from "react";

import {
  useLocation,
} from "react-router-dom";

import {
  listarInventariosFisicos,
} from "../api/inventariosFisicos";

import type {
  InventarioFisico,
} from "../types/inventarioFisico";

import "./AjusteInventarioBanner.css";


type AjusteActivo = {
  almacenCodigo: string;
  inventario: InventarioFisico;
};


export function AjusteInventarioBanner() {
  const location = useLocation();

  const [
    activos,
    setActivos,
  ] = useState<AjusteActivo[]>([]);

  const esPaginaAlmacen =
    location.pathname.startsWith(
      "/almacen/",
    );

  const esPaginaHse =
    location.pathname.startsWith(
      "/hse/",
    );

  const esInventarioAlmacen =
    location.pathname
      === "/almacen/inventario-fisico";

  const esInventarioHse =
    location.pathname.startsWith(
      "/hse/inventario-fisico",
    );

  const [operativos, setOperativos] = useState<AlmacenesOperativos | null>(null);
  useEffect(() => { void almacenesOperativos().then(setOperativos).catch(() => setOperativos(null)); }, []);

  const almacenesAConsultar =
    esPaginaAlmacen
      ? (
        esInventarioAlmacen
          ? []
          : [operativos?.PRINCIPAL?.codigo].filter(Boolean) as string[]
      )
      : esPaginaHse
        ? (
          esInventarioHse
            ? []
            : [operativos?.EPP?.codigo, operativos?.BOTIQUIN?.codigo, operativos?.KIT?.codigo].filter(Boolean) as string[]
        )
        : [];

  const claveAlmacenes =
    almacenesAConsultar.join("|");

  useEffect(() => {
    if (almacenesAConsultar.length === 0) {
      setActivos([]);
      return;
    }

    let vigente = true;

    const cargar = async () => {
      try {
        const resultados =
          await Promise.all(
            almacenesAConsultar.map(
              async (almacenCodigo) => {
                const respuesta =
                  await listarInventariosFisicos({
                    almacen_codigo: almacenCodigo,
                  });

                const inventario =
                  respuesta.items.find(
                    (item) =>
                      item.estado === "EN_CONTEO"
                      || item.estado
                        === "EN_REVISION",
                  ) ?? null;

                return inventario
                  ? {
                    almacenCodigo,
                    inventario,
                  }
                  : null;
              },
            ),
          );

        if (!vigente) {
          return;
        }

        setActivos(
          resultados.filter(
            (
              item,
            ): item is AjusteActivo =>
              item !== null,
          ),
        );
      } catch {
        if (vigente) {
          setActivos([]);
        }
      }
    };

    void cargar();

    const timer = window.setInterval(
      () => {
        void cargar();
      },
      15000,
    );

    return () => {
      vigente = false;
      window.clearInterval(timer);
    };
  }, [
    claveAlmacenes,
    location.pathname,
  ]);

  if (activos.length === 0) {
    return null;
  }

  return (
    <>
      {activos.map((activo) => (
        <div
          className="ajuste-inventario-banner"
          role="status"
          key={activo.almacenCodigo}
        >
          <strong>
            Almacén en ajuste de inventario
          </strong>

          <span>
            {activo.almacenCodigo}
            {" · "}
            {activo.inventario.codigo}
            {" · "}
            {activo.inventario.responsable_nombre}
            {". "}
            {activo.almacenCodigo === operativos?.EPP?.codigo
              ? (
                "Las compras y entregas EPP "
                + "registradas durante este proceso "
                + "quedarán pendientes y se "
                + "aplicarán automáticamente "
                + "al finalizar el ajuste."
              )
              : activo.almacenCodigo === operativos?.BOTIQUIN?.codigo
                ? (
                  "Las reposiciones HSE de botiquines "
                  + "registradas durante este proceso "
                  + "quedarán pendientes y se "
                  + "aplicarán automáticamente "
                  + "al finalizar el ajuste."
                )
                : activo.almacenCodigo === operativos?.KIT?.codigo
                  ? (
                    "Las reposiciones HSE de kits antiderrame "
                    + "registradas durante este proceso "
                    + "quedarán pendientes y se "
                    + "aplicarán automáticamente "
                    + "al finalizar el ajuste."
                  )
                  : (
                    "Las compras, entregas y devoluciones "
                    + "registradas durante este proceso "
                    + "quedarán pendientes y se "
                    + "aplicarán automáticamente "
                    + "al finalizar el ajuste."
                  )}
          </span>
        </div>
      ))}
    </>
  );
}
