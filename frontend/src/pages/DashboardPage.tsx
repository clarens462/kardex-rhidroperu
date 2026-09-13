import {
  IconDocumentos,
  IconEpp,
  IconMaar,
  IconSimular,
  IconStockArrow,
  IconStockBuscar,
  IconStockGeneral,
} from "../ui/iconBank";

import {
  Link,
} from "react-router-dom";

import { useAuth } from "../auth/AuthContext";

import type {
  RolUsuario,
} from "../types/auth";


interface ModuleCard {
  title: string;
  description: string;
  path: string;
  icon: typeof IconStockBuscar;
  roles: RolUsuario[];
}


const modulos: ModuleCard[] = [
  {
    title: "Almacén",
    description:
      "Stock, compras, entregas, devoluciones y trazabilidad FIFO.",
    path: "/almacen/stock",
    icon: IconStockBuscar,
    roles: [
      "ADMIN",
      "ALMACEN",
      "CONSULTA",
    ],
  },
  {
    title: "EPP",
    description:
      "Dotaciones, trabajadores, matrices y control de vida útil.",
    path: "/hse/epp",
    icon: IconEpp,
    roles: [
      "ADMIN",
      "HSE",
    ],
  },
  {
    title: "Activos HSE",
    description:
      "Botiquines, extintores, kits e inspecciones operativas.",
    path: "/hse/activos",
    icon: IconStockGeneral,
    roles: [
      "ADMIN",
      "HSE",
    ],
  },
  {
    title: "MAAR",
    description:
      "Registro y seguimiento de observaciones de seguridad.",
    path: "/maar",
    icon: IconMaar,
    roles: [
      "ADMIN",
      "HSE",
    ],
  },
  {
    title: "Documentos",
    description:
      "Documentación de compras y flujo de revisión.",
    path: "/documentos",
    icon: IconDocumentos,
    roles: [
      "ADMIN",
      "ALMACEN",
      "HSE",
      "CONTABILIDAD",
    ],
  },
  {
    title: "Operación",
    description:
      "Consulta central de movimientos y operaciones registradas.",
    path: "/almacen/movimientos",
    icon: IconSimular,
    roles: [
      "ADMIN",
      "ALMACEN",
      "CONSULTA",
    ],
  },
];


export function DashboardPage() {
  const {
    usuario,
  } = useAuth();

  if (!usuario) {
    return null;
  }

  const visibles =
    modulos.filter(
      (modulo) =>
        modulo.roles.includes(
          usuario.rol
        )
    );

  return (
    <div className="page-stack">
      <section className="page-heading">
        <div>
          <span className="eyebrow">
            Panel principal
          </span>

          <h1>
            Hola, {usuario.nombre}
          </h1>

          <p>
            Accede a los módulos
            habilitados para tu rol
            <strong>
              {" "}
              {usuario.rol}
            </strong>
            .
          </p>
        </div>
      </section>

      <section className="dashboard-summary">
        <article className="summary-card">
          <span>
            Módulos disponibles
          </span>
          <strong>
            {visibles.length}
          </strong>
          <small>
            según tu perfil
          </small>
        </article>

        <article className="summary-card">
          <span>
            Sesión
          </span>
          <strong className="summary-status">
            Activa
          </strong>
          <small>
            autenticación validada
          </small>
        </article>

        <article className="summary-card">
          <span>
            Plataforma
          </span>
          <strong className="summary-status">
            Operativa
          </strong>
          <small>
            Kardex + HSE
          </small>
        </article>
      </section>

      <section>
        <div className="section-heading">
          <div>
            <h2>
              Módulos
            </h2>
            <p>
              Selecciona una función
              para comenzar.
            </p>
          </div>
        </div>

        <div className="module-grid">
          {visibles.map(
            ({
              title,
              description,
              path,
              icon: Icon,
            }) => (
              <Link
                className="module-card"
                to={path}
                key={path}
              >
                <div className="module-icon">
                  <Icon size={22} />
                </div>

                <div className="module-card-body">
                  <h3>
                    {title}
                  </h3>

                  <p>
                    {description}
                  </p>
                </div>

                <IconStockArrow
                  className="module-arrow"
                  size={20}
                />
              </Link>
            )
          )}
        </div>
      </section>
    </div>
  );
}
