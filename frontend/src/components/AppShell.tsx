import {
  useState,
} from "react";

import {
  NavLink,
  Outlet,
  useLocation,
  useNavigate,
} from "react-router-dom";

import {
  IconActivosHse,
  IconAdministracion,
  IconAuditoria,
  IconCerrar,
  IconCompras,
  IconDashboard,
  IconDevoluciones,
  IconDocumentos,
  IconEntregas,
  IconEpp,
  IconInspecciones,
  IconLogout,
  IconMaar,
  IconMatrices,
  IconMenu,
  IconMovimientos,
  IconReposiciones,
  IconStock,
  IconStockEvolucion,
  IconTrabajadores,
} from "../ui/iconBank";

import type {
  LucideIcon,
} from "../ui/iconBank";

import { useAuth } from "../auth/AuthContext";
import { AjusteInventarioBanner } from "./AjusteInventarioBanner";

import type {
  RolUsuario,
} from "../types/auth";


interface NavItem {
  label: string;
  path: string;
  icon: LucideIcon;
  roles?: RolUsuario[];
}


interface NavGroup {
  label: string;
  roles?: RolUsuario[];
  items: NavItem[];
}


const grupos: NavGroup[] = [
  {
    label: "General",
    items: [
      {
        label: "Dashboard",
        path: "/dashboard",
        icon: IconDashboard,
      },
    ],
  },
  {
    label: "Almacén",
    roles: [
      "ADMIN",
      "ALMACEN",
      "CONSULTA",
    ],
    items: [
      {
        label: "Stock",
        path: "/almacen/stock",
        icon: IconStock,
      },
      {
        label: "Compras",
        path: "/almacen/compras",
        icon: IconCompras,
        roles: [
          "ADMIN",
          "ALMACEN",
        ],
      },
      {
        label: "Entregas",
        path: "/almacen/entregas",
        icon: IconEntregas,
        roles: [
          "ADMIN",
          "ALMACEN",
        ],
      },
      {
        label: "Devoluciones",
        path: "/almacen/devoluciones",
        icon: IconDevoluciones,
        roles: [
          "ADMIN",
          "ALMACEN",
        ],
      },
      {
        label: "Ajustes",
        path: "/almacen/ajustes",
        icon: IconStockEvolucion,
        roles: [
          "ADMIN",
          "ALMACEN",
        ],
      },
      {
        label: "Ajuste de inventario",
        path: "/almacen/inventario-fisico",
        icon: IconStockEvolucion,
        roles: [
          "ADMIN",
          "ALMACEN",
        ],
      },
      {
        label: "Movimientos",
        path: "/almacen/movimientos",
        icon: IconMovimientos,
      },
      {
        label: "Reportes",
        path: "/almacen/reportes",
        icon: IconDashboard,
      },
    ],
  },
  {
    label: "HSE",
    roles: [
      "ADMIN",
      "HSE",
    ],
    items: [
      {
        label: "EPP",
        path: "/hse/epp",
        icon: IconEpp,
      },
      {
        label: "Ajuste de inventario",
        path: "/hse/inventario-fisico",
        icon: IconStockEvolucion,
      },
      {
        label: "Trabajadores",
        path: "/hse/trabajadores",
        icon: IconTrabajadores,
      },
      {
        label: "Matrices EPP",
        path: "/hse/matrices",
        icon: IconMatrices,
      },
      {
        label: "Activos HSE",
        path: "/hse/activos",
        icon: IconActivosHse,
      },
      {
        label: "Inspecciones",
        path: "/hse/inspecciones",
        icon: IconInspecciones,
      },
      {
        label: "Reposiciones",
        path: "/hse/reposiciones",
        icon: IconReposiciones,
      },
    ],
  },
  {
    label: "Seguridad",
    roles: [
      "ADMIN",
      "HSE",
    ],
    items: [
      {
        label: "MAAR",
        path: "/maar",
        icon: IconMaar,
      },
    ],
  },
  {
    label: "Gestión",
    items: [
      {
        label: "Documentos",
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
        label: "Auditoría",
        path: "/auditoria",
        icon: IconAuditoria,
        roles: [
          "ADMIN",
        ],
      },
      {
        label: "Administración",
        path: "/administracion",
        icon: IconAdministracion,
        roles: [
          "ADMIN",
        ],
      },
    ],
  },
];


function permitido(
  rol: RolUsuario,
  roles?: RolUsuario[]
) {
  return (
    !roles ||
    roles.includes(rol)
  );
}


export function AppShell() {
  const {
    usuario,
    cerrarSesion,
  } = useAuth();

  const navigate = useNavigate();
  const location = useLocation();

  const [
    menuAbierto,
    setMenuAbierto,
  ] = useState(false);

  if (!usuario) {
    return null;
  }


  function salir() {
    cerrarSesion();
    navigate(
      "/login",
      {
        replace: true,
      }
    );
  }


  return (
    <div className="app-layout">
      <aside
        className={
          menuAbierto
            ? "sidebar sidebar-open"
            : "sidebar"
        }
      >
        <div className="brand">
          <div className="brand-mark">
            <img
              src="/brand/rhidroperu-isotipo.png"
              alt=""
              className="brand-isotipo"
              aria-hidden="true"
            />
          </div>

          <div>
            <strong>
              RHIDROPERU
            </strong>
            <span>
              Kardex & HSE
            </span>
          </div>

          <button
            className="icon-button sidebar-close"
            type="button"
            aria-label="Cerrar menú"
            onClick={() =>
              setMenuAbierto(false)
            }
          >
            <IconCerrar size={20} />
          </button>
        </div>

        <nav className="sidebar-nav">
          {grupos
            .filter((grupo) =>
              permitido(
                usuario.rol,
                grupo.roles
              )
            )
            .map((grupo) => {
              const items =
                grupo.items.filter(
                  (item) =>
                    permitido(
                      usuario.rol,
                      item.roles
                    )
                );

              if (!items.length) {
                return null;
              }

              return (
                <div
                  className="nav-group"
                  key={grupo.label}
                >
                  <div className="nav-group-label">
                    {grupo.label}
                  </div>

                  {items.map(
                    ({
                      label,
                      path,
                      icon: Icon,
                    }) => (
                      <NavLink
                        key={path}
                        to={path}
                        className={({
                          isActive,
                        }) =>
                          isActive
                            ? "nav-link nav-link-active"
                            : "nav-link"
                        }
                        onClick={() =>
                          setMenuAbierto(
                            false
                          )
                        }
                      >
                        <Icon
                          size={19}
                        />
                        <span>
                          {label}
                        </span>
                      </NavLink>
                    )
                  )}
                </div>
              );
            })}
        </nav>

        <div className="sidebar-user">
          <div>
            <strong>
              {usuario.nombre}
            </strong>

            <span>
              {usuario.rol}
            </span>
          </div>

          <button
            className="logout-button"
            type="button"
            onClick={salir}
          >
            <IconLogout size={18} />
            Salir
          </button>
        </div>
      </aside>

      {menuAbierto && (
        <button
          type="button"
          className="sidebar-overlay"
          aria-label="Cerrar menú"
          onClick={() =>
            setMenuAbierto(false)
          }
        />
      )}

      <main className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button
              className="icon-button mobile-menu"
              type="button"
              aria-label="Abrir menú"
              onClick={() =>
                setMenuAbierto(true)
              }
            >
              <IconMenu size={22} />
            </button>

            <div>
              <span className="eyebrow">
                Sistema integrado
              </span>
              <strong>
                RHIDROPERU
              </strong>
            </div>
          </div>

          <div className="topbar-user">
            <div
              className="user-avatar"
              aria-hidden="true"
            >
              {usuario.nombre
                .trim()
                .charAt(0)
                .toUpperCase()}
            </div>

            <div>
              <strong>
                {usuario.nombre}
              </strong>
              <span>
                {usuario.rol}
              </span>
            </div>
          </div>
        </header>

        <section
          className="content-area"
          key={location.pathname}
        >
          <AjusteInventarioBanner />
          <Outlet />
        </section>
      </main>
    </div>
  );
}
