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
  Boxes,
  ClipboardCheck,
  FileText,
  HardHat,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  PackageSearch,
  RefreshCcw,
  ScrollText,
  Settings,
  ShieldCheck,
  ShoppingCart,
  TriangleAlert,
  Users,
  X,
} from "lucide-react";

import type {
  LucideIcon,
} from "lucide-react";

import { useAuth } from "../auth/AuthContext";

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
        icon: LayoutDashboard,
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
        icon: PackageSearch,
      },
      {
        label: "Compras",
        path: "/almacen/compras",
        icon: ShoppingCart,
        roles: [
          "ADMIN",
          "ALMACEN",
        ],
      },
      {
        label: "Entregas",
        path: "/almacen/entregas",
        icon: ClipboardCheck,
        roles: [
          "ADMIN",
          "ALMACEN",
        ],
      },
      {
        label: "Devoluciones",
        path: "/almacen/devoluciones",
        icon: RefreshCcw,
        roles: [
          "ADMIN",
          "ALMACEN",
        ],
      },
      {
        label: "Movimientos",
        path: "/almacen/movimientos",
        icon: History,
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
        icon: ShieldCheck,
      },
      {
        label: "Trabajadores",
        path: "/hse/trabajadores",
        icon: Users,
      },
      {
        label: "Matrices EPP",
        path: "/hse/matrices",
        icon: Boxes,
      },
      {
        label: "Activos HSE",
        path: "/hse/activos",
        icon: HardHat,
      },
      {
        label: "Inspecciones",
        path: "/hse/inspecciones",
        icon: ClipboardCheck,
      },
      {
        label: "Reposiciones",
        path: "/hse/reposiciones",
        icon: RefreshCcw,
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
        icon: TriangleAlert,
      },
    ],
  },
  {
    label: "Gestión",
    items: [
      {
        label: "Documentos",
        path: "/documentos",
        icon: FileText,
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
        icon: ScrollText,
        roles: [
          "ADMIN",
        ],
      },
      {
        label: "Administración",
        path: "/administracion",
        icon: Settings,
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
            RH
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
            <X size={20} />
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
            <LogOut size={18} />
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
              <Menu size={22} />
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
          <Outlet />
        </section>
      </main>
    </div>
  );
}
