import {
  useEffect,
  useRef,
} from "react";

import {
  Outlet,
  useLocation,
  useNavigate,
} from "react-router-dom";

import {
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
  IconMaar,
  IconMatrices,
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
import { KxShell, KxTopBar } from './v2/KxShell';
import '../styles/kardex-v2-erp.css';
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
    items: [{ label: 'Proyectos y obras', path: '/maestros/proyectos', icon: IconAdministracion }, { label: 'Empresas gestionadas', path: '/maestros/empresas', icon: IconAdministracion }, { label: 'Almacenes', path: '/maestros/almacenes', icon: IconStock },{ label: 'Áreas de la empresa', path: '/maestros/areas', icon: IconAdministracion },{label:'Productos',path:'/maestros/productos',icon:IconStock},{label:'Proveedores',path:'/maestros/proveedores',icon:IconAdministracion},{label:'Trabajadores',path:'/maestros/trabajadores',icon:IconTrabajadores},{label:'Cargos',path:'/maestros/cargos',icon:IconAdministracion},{label:'Transporte',path:'/maestros/transporte',icon:IconAdministracion}],
  },
  {
    label: "Almacén",
    roles: [
      "ADMIN",
      "ALMACEN",
      "CONSULTA",
      "CONTABILIDAD",
    ],
    items: [
      {
        label: "Stock",
        path: "/almacen/stock",
        roles: ['ADMIN', 'ALMACEN', 'CONSULTA'],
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
        roles: ['ADMIN', 'ALMACEN', 'CONSULTA'],
        icon: IconMovimientos,
      },
      {
        label: "Reportes",
        path: "/almacen/reportes",
        roles: ['ADMIN', 'ALMACEN', 'CONSULTA'],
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
      { label: 'Perfil empresarial', path: '/administracion/perfil', icon: IconAdministracion, roles: ['ADMIN','ALMACEN'] },
      { label: 'Configuración de entregas', path: '/administracion/entregas', icon: IconAdministracion, roles: ['ADMIN'] },
      { label: 'Conexión SUNAT GRE', path: '/administracion/empresas/sunat-gre', icon: IconAdministracion, roles: ['ADMIN', 'ALMACEN'] },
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
  const operacionPermitida = (path: string) => path === '/almacen/stock' && lecturaStock === false ? false : (path.startsWith('/hse/') || path === '/maar') && modulosContratados && !modulosContratados.hse ? false : path === '/almacen/guias' && modulosContratados && !modulosContratados.gre ? false : path === '/almacen/gre-externas' && (!modulosContratados || modulosContratados.gre) ? false : path === '/administracion/empresas/sunat-gre' ? !!(greCaps?.['gre.ver'] || greCaps?.['gre.preparar']) : path === '/almacen/ajustes' ? puedeInventario(inventarioCaps, 'positivos.crear') || puedeInventario(inventarioCaps, 'negativos.crear')
    : path.endsWith('/inventario-fisico') ? (!modulosContratados || modulosContratados.inventario_fisico) && puedeInventario(inventarioCaps, 'inventarios_fisicos.ver') : true;
  const maestrosPermitidos: Record<string, boolean | undefined> = {
    '/maestros/proyectos': proyectosAcceso.capacidades?.ver, '/maestros/empresas': proyectosAcceso.capacidades?.ver,
    '/maestros/almacenes': almacenesDisponible, '/maestros/areas': areasDisponible, '/maestros/transporte': greCaps?.['transporte.ver'] || greCaps?.['transporte.gestionar'], '/maestros/productos': configuracionCaps?.['compras.catalogos.productos.ver'],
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

  const mainRef = useRef<HTMLElement>(null);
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


  function salir() {
    cerrarSesion();
    navigate(
      "/login",
      {
        replace: true,
      }
    );
  }


  const modulos = grupos
    .filter(grupo => (grupo.label !== 'Configuración inicial' || onboardingDisponible || almacenesDisponible || configuracionCaps?.['trabajadores.ver'] || configuracionCaps?.['cargos.ver']) && (grupo.label !== 'Maestros' || Object.values(maestrosPermitidos).some(Boolean)) && permitido(usuario.rol, grupo.roles))
    .flatMap(grupo => grupo.items.filter(item => (item.path !== '/administracion/roles' || accesoRoles) && (grupo.label !== 'Maestros' || maestrosPermitidos[item.path]) && operacionPermitida(item.path) && permitido(usuario.rol, item.roles)));
  return <KxShell modulos={modulos} nombreEmpresa={nombreTenant} logoEmpresa={logoTenant} descartarLogo={descartarLogoTenant} mainRef={mainRef} salir={salir}>
    {location.pathname !== '/almacen/entregas' && <KxTopBar ruta={activeGroup?.label ?? 'Inicio'} actual={tituloPagina ?? 'Kardex'} usuario={usuario.nombre} salir={salir} />}
    <AjusteInventarioBanner /><Outlet />
  </KxShell>;
}
