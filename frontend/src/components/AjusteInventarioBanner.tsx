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


export function AjusteInventarioBanner() {
  const location = useLocation();

  const [
    activo,
    setActivo,
  ] = useState<InventarioFisico | null>(
    null,
  );

  const esPaginaAlmacen =
    location.pathname.startsWith(
      "/almacen/",
    );

  const esPaginaHse =
    location.pathname.startsWith(
      "/hse/",
    );

  const almacenCodigo =
    esPaginaHse
      ? "HSE-EPP"
      : esPaginaAlmacen
        ? "ALM-001"
        : null;

  const rutaAjuste =
    esPaginaHse
      ? "/hse/inventario-fisico"
      : esPaginaAlmacen
        ? "/almacen/inventario-fisico"
        : null;

  const esPaginaAjuste =
    rutaAjuste !== null
    && location.pathname === rutaAjuste;

  useEffect(() => {
    if (
      almacenCodigo === null
      || esPaginaAjuste
    ) {
      setActivo(null);
      return;
    }

    let vigente = true;

    const cargar = async () => {
      try {
        const respuesta =
          await listarInventariosFisicos({
            almacen_codigo: almacenCodigo,
          });

        if (!vigente) {
          return;
        }

        const encontrado =
          respuesta.items.find(
            (item) =>
              item.estado === "EN_CONTEO"
              || item.estado === "EN_REVISION",
          ) ?? null;

        setActivo(encontrado);
      } catch {
        if (vigente) {
          setActivo(null);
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
    almacenCodigo,
    esPaginaAjuste,
    location.pathname,
  ]);

  if (!activo) {
    return null;
  }

  return (
    <div
      className="ajuste-inventario-banner"
      role="status"
    >
      <strong>
        {"Almacén en ajuste de inventario"}
      </strong>

      <span>
        {activo.codigo}
        {" · "}
        {activo.responsable_nombre}
        {". "}
        {esPaginaHse
          ? (
            "Las compras y entregas EPP "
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
  );
}
