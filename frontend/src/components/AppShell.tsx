import {
  useState,
  useEffect,
  useRef,
} from "react";

import {
  Link,
  NavLink,
  Outlet,
  useLocation,
  useNavigate,
} from "react-router-dom";

import {
  IconBuscar,
  IconActivosHse,
  IconAdministracion,
  IconAuditoria,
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
  IconProveedor,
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
import { useAccesoRoles } from '../hooks/useAccesoRoles';
import { AjusteInventarioBanner } from "./AjusteInventarioBanner";
import { useCapacidadesProyectos } from '../hooks/useCapacidadesProyectos';
import { useOnboardingDisponible } from '../hooks/useOnboardingDisponible';
import { useCapacidadesAlmacenes } from '../hooks/useCapacidadesAlmacenes';
import { useGestionAreas, useLecturaStock, useModulosOrganizacion } from '../hooks/useModulosOrganizacion';
import { useCapacidadesGre } from '../hooks/useCapacidadesGre';
import { useCapacidadesConfiguracion } from '../hooks/useCapacidadesConfiguracion';
import { puedeInventario, useCapacidadesInventario } from '../hooks/useCapacidadesInventario';
import { PlatformBrand } from './PlatformBrand';
import { KxShell } from './v2/KxShell';
import './AppShell.css';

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
    label: "Inicio",
    items: [
      {
        label: "Dashboard",
        path: "/dashboard",
        icon: IconDashboard,
      },
    ],
  },
  {
    label: 'Configuración inicial',
    roles: ['ADMIN', 'ALMACEN'],
    items: [{label:'Configurar mi empresa',path:'/configuracion-inicial',icon:IconAdministracion}],
  },
  {
    label: "Maestros",
    roles: ['ADMIN', 'ALMACEN', 'HSE', 'CONTABILIDAD', 'CONSULTA'],
    items: [{ label: 'Proyectos y obras', path: '/maestros/proyectos', icon: IconAdministracion }, { label: 'Empresas gestionadas', path: '/maestros/empresas', icon: IconAdministracion }, { label: 'Almacenes', path: '/maestros/almacenes', icon: IconStock },{ label: 'Áreas de requerimiento', path: '/maestros/areas-requerimiento', icon: IconStock },{label:'Productos',path:'/maestros/productos',icon:IconStock},{label:'Proveedores',path:'/maestros/proveedores',icon:IconAdministracion},{label:'Trabajadores',path:'/maestros/trabajadores',icon:IconTrabajadores},{label:'Cargos',path:'/maestros/cargos',icon:IconAdministracion},{label:'Transporte',path:'/maestros/transporte',icon:IconAdministracion}],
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
        label: "GRE emitidas en SUNAT",
        path: "/almacen/gre-externas",
        icon: IconDocumentos,
        roles: ["ADMIN", "ALMACEN", "CONTABILIDAD"],
      },
      {
        label: "Guías de remisión",
        path: "/almacen/guias",
        icon: IconDocumentos,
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
    label: "Administración",
    items: [
      { label: 'Roles y permisos', path: '/administracion/roles', icon: IconAdministracion },
      { label: 'Perfil empresarial', path: '/administracion/perfil', icon: IconAdministracion, roles: ['ADMIN','ALMACEN','HSE','CONTABILIDAD','CONSULTA'] },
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
  const accesoRoles = useAccesoRoles();
  const onboardingDisponible = useOnboardingDisponible();
  const proyectosAcceso = useCapacidadesProyectos();
  const almacenesDisponible = useCapacidadesAlmacenes();
  const configuracionCaps = useCapacidadesConfiguracion();
  const greCaps = useCapacidadesGre();
  const inventarioCaps = useCapacidadesInventario();
  // Operational entries follow effective capabilities (role-only visibility showed forms the server rejects).
  const modulosContratados = useModulosOrganizacion();
  const areasDisponible = useGestionAreas();
  const lecturaStock = useLecturaStock();
  const operacionPermitida = (path: string) => path === '/almacen/stock' && lecturaStock === false ? false : (path.startsWith('/hse/') || path === '/maar') && modulosContratados && !modulosContratados.hse ? false : path === '/almacen/guias' && modulosContratados && !modulosContratados.gre ? false : path === '/almacen/gre-externas' && (!modulosContratados || modulosContratados.gre) ? false : path === '/almacen/ajustes' ? puedeInventario(inventarioCaps, 'positivos.crear') || puedeInventario(inventarioCaps, 'negativos.crear')
    : path.endsWith('/inventario-fisico') ? (!modulosContratados || modulosContratados.inventario_fisico) && puedeInventario(inventarioCaps, 'inventarios_fisicos.ver') : true;
  const maestrosPermitidos: Record<string, boolean | undefined> = {
    '/maestros/proyectos': proyectosAcceso.capacidades?.ver, '/maestros/empresas': proyectosAcceso.capacidades?.ver,
    '/maestros/almacenes': almacenesDisponible, '/maestros/areas-requerimiento': areasDisponible, '/maestros/transporte': greCaps?.['transporte.ver'] || greCaps?.['transporte.gestionar'], '/maestros/productos': configuracionCaps?.['compras.catalogos.productos.ver'],
    '/maestros/unidades': onboardingDisponible, '/maestros/proveedores': configuracionCaps?.['cotizaciones.catalogos.proveedores.ver'], '/maestros/trabajadores': configuracionCaps?.['trabajadores.ver'], '/maestros/cargos': configuracionCaps?.['cargos.ver'],
  };
  const {
    usuario,
    cerrarSesion,
    logoTenant,
    descartarLogoTenant,
  } = useAuth();

  const navigate = useNavigate();
  const location = useLocation();

  const [
    menuAbierto,
    setMenuAbierto,
  ] = useState(false);

  const [navSearch, setNavSearch] = useState("");
  const [compact, setCompact] = useState(() => window.matchMedia('(max-width: 1024px)').matches);
  const menuRef = useRef<HTMLButtonElement>(null);
  const mainRef = useRef<HTMLElement>(null);
  useEffect(() => {
    const media = window.matchMedia('(max-width: 1024px)');
    const update = () => { setCompact(media.matches); setMenuAbierto(false); };
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, []);
  useEffect(() => {
    if (!compact || !menuAbierto) return;
    const keyboard = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault(); setMenuAbierto(false); menuRef.current?.focus();
      }
    };
    document.addEventListener('keydown', keyboard);
    return () => document.removeEventListener('keydown', keyboard);
  }, [compact, menuAbierto]);
  useEffect(() => { mainRef.current?.focus(); }, [location.pathname]);
  const isProducts = location.pathname === '/configuracion-inicial/productos';
  const activeGroup = grupos.find(group => group.items.some(item => item.path === (isProducts ? '/configuracion-inicial' : location.pathname)));
  const activeItem = isProducts ? { label: 'Productos e inventario' } : activeGroup?.items.find(item => item.path === location.pathname);
  const tituloPagina = activeItem?.label ?? (location.pathname.startsWith('/administracion/roles') ? 'Roles y permisos' : null);
  useEffect(() => { document.title = tituloPagina ? `${tituloPagina} · Kardex` : 'Kardex'; }, [tituloPagina]);

  if (!usuario) {
    return null;
  }

  const identidad = usuario.identidad_tenant?.tenant_id === usuario.tenant_id ? usuario.identidad_tenant : null;
  const nombreTenant = identidad?.nombre_mostrado.trim() || 'Mi empresa';
  const inicialesTenant = identidad?.nombre_mostrado.trim().split(/\s+/).slice(0, 2).map(palabra => Array.from(palabra)[0]).join('').toLocaleUpperCase('es');


  function salir() {
    cerrarSesion();
    navigate(
      "/login",
      {
        replace: true,
      }
    );
  }


  // Piloto V2: solo Entregas. Mismos filtros de acceso que el menú actual; aquí no se decide ningún permiso.
  if (location.pathname === '/almacen/entregas') {
    const modulos = grupos
      .filter(grupo => (grupo.label !== 'Configuración inicial' || onboardingDisponible || almacenesDisponible || configuracionCaps?.['trabajadores.ver'] || configuracionCaps?.['cargos.ver']) && (grupo.label !== 'Maestros' || Object.values(maestrosPermitidos).some(Boolean)) && permitido(usuario.rol, grupo.roles))
      .flatMap(grupo => grupo.items.filter(item => (item.path !== '/administracion/roles' || accesoRoles) && (grupo.label !== 'Maestros' || maestrosPermitidos[item.path]) && operacionPermitida(item.path) && permitido(usuario.rol, item.roles)));
    return <KxShell modulos={modulos} nombreEmpresa={nombreTenant} mainRef={mainRef} salir={salir}><AjusteInventarioBanner /><Outlet /></KxShell>;
  }

  return (
    <div className="app-layout kardex-shell">
      <a className="skip-link" href="#main-content" onClick={event => { event.preventDefault(); mainRef.current?.focus(); }}>Saltar al contenido</a>
      <aside
        id="erp-navigation"
        aria-label="Navegación de módulos"
        className={
          menuAbierto
            ? "sidebar sidebar-open"
            : "sidebar"
        }
      >
        <div className="brand">
          <PlatformBrand />
          <button
            className="shell-menu-toggle"
            type="button"
            ref={menuRef}
            aria-expanded={menuAbierto}
            aria-controls="shell-navigation"
            onClick={() => setMenuAbierto(value => !value)}
          >
            <IconMenu size={18} aria-hidden="true" />
            {menuAbierto ? 'Cerrar menú' : 'Menú'}
          </button>
        </div>
        <div className="shell-client" key={`${usuario.tenant_id}:${usuario.id}`}>
          <span className="shell-client-symbol" aria-hidden="true">{logoTenant ? <img src={logoTenant} alt="" width={36} height={36} onError={descartarLogoTenant} /> : inicialesTenant || <IconProveedor size={20} />}</span>
          <div>
            <strong>{nombreTenant}</strong>
            <span>Cliente de Kardex ERP</span>
          </div>
        </div>
        {/* Private tenant identity is shared by the authenticated session, never a managed company. */}
        <div className="shell-navigation" id="shell-navigation" hidden={compact && !menuAbierto}>
        <label className="nav-search">
          <IconBuscar size={18} aria-hidden="true" />
          <input type="search" aria-label="Buscar módulo" placeholder="Buscar módulo…" value={navSearch}
            onChange={event => setNavSearch(event.target.value)} />
        </label>
        <nav className="sidebar-nav" aria-label="Módulos">
          {grupos
            .filter((grupo) =>
              (grupo.label !== 'Configuración inicial' || onboardingDisponible || almacenesDisponible || configuracionCaps?.['trabajadores.ver'] || configuracionCaps?.['cargos.ver']) && (grupo.label !== 'Maestros' || Object.values(maestrosPermitidos).some(Boolean)) && permitido(
                usuario.rol,
                grupo.roles
              )
            )
            .map((grupo) => {
              const items =
                grupo.items.filter(
                  (item) =>
                    (item.path !== '/administracion/roles' || accesoRoles) &&
                    (grupo.label !== 'Maestros' || maestrosPermitidos[item.path]) &&
                    operacionPermitida(item.path) &&
                    permitido(
                      usuario.rol,
                      item.roles
                    ) && item.label.toLocaleLowerCase("es").includes(navSearch.toLocaleLowerCase("es"))
                );

              if (!items.length) {
                return null;
              }

              if (!grupo.items.some(item => permitido(usuario.rol, item.roles) && item.label.toLocaleLowerCase("es").includes(navSearch.toLocaleLowerCase("es")))) return null;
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
                        end
                        className={({
                          isActive,
                        }) =>
                          isActive || (path === '/configuracion-inicial' && isProducts)
                            ? "nav-link nav-link-active"
                            : "nav-link"
                        }
                        onClick={() => {
                          setMenuAbierto(false);
                          if (compact) mainRef.current?.focus();
                        }}
                      >
                        <Icon
                          size={19}
                          aria-hidden="true"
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
        </div>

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
            <IconLogout size={18} aria-hidden="true" />
            Salir
          </button>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <div>
              <nav className="breadcrumbs" aria-label="Ubicación">
                <Link to="/dashboard">Inicio</Link>
                {activeGroup && activeGroup.label !== 'Inicio' && <><span aria-hidden="true">/</span><span>{activeGroup.label}</span></>}
                {activeItem && <><span aria-hidden="true">/</span><span aria-current="page">{activeItem.label}</span></>}
              </nav>
              <span className="company-context">{nombreTenant} · Cliente de Kardex ERP</span>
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

        <main
          className="content-area"
          id="main-content"
          ref={mainRef}
          tabIndex={-1}
        >
          <AjusteInventarioBanner />
          <Outlet />
        </main>
      </div>
    </div>
  );
}
