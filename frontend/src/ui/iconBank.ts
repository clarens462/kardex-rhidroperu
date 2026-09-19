/*
=========================================================
RHIDROPERU - BANCO OFICIAL DE ICONOS
=========================================================

Reglas:
- Libreria unica: lucide-react.
- No mezclar otras librerias.
- strokeWidth recomendado: 1.8.
- 16px acciones pequenas.
- 18px botones.
- 20px tarjetas.
- 22px indicadores principales.
*/

/* Navegacion */
export {
  LayoutDashboard as IconDashboard,
  PackageOpen as IconStock,
  ShoppingCart as IconCompras,
  PackageCheck as IconEntregas,
  RotateCcw as IconDevoluciones,
  History as IconMovimientos,

  ShieldCheck as IconEpp,
  Users as IconTrabajadores,
  Network as IconMatrices,
  HardHat as IconActivosHse,
  ClipboardList as IconInspecciones,

  FileText as IconDocumentos,
  ScrollText as IconAuditoria,
  Settings as IconAdministracion,
} from "lucide-react";


/* Maestros */
export {
  Package as IconProducto,
  Warehouse as IconAlmacen,
  Building2 as IconProveedor,
  FolderKanban as IconProyecto,
  UserRound as IconUsuario,
} from "lucide-react";


/* Stock */
export {
  PackageOpen as IconStockDisponible,
  Boxes as IconStockGeneral,
  TrendingUp as IconStockEvolucion,
  ArrowRight as IconStockArrow,
  CircleAlert as IconStockAlerta,
} from "lucide-react";


/* Acciones CRUD */
export {
  Plus as IconAgregar,
  Pencil as IconEditar,
  Trash2 as IconEliminar,
  Save as IconGuardar,
  X as IconCerrar,
  Search as IconBuscar,
  RefreshCw as IconActualizar,
  Filter as IconFiltrar,
} from "lucide-react";


/* Procesos */
export {
  ClipboardCheck as IconSimular,
  CircleCheck as IconConfirmar,
  Ban as IconAnular,
  Send as IconEnviar,
  Upload as IconSubir,
  Download as IconDescargar,
  Printer as IconImprimir,
} from "lucide-react";


/* Estados */
export {
  CircleCheck as IconExito,
  TriangleAlert as IconAdvertencia,
  CircleX as IconError,
  Info as IconInfo,
} from "lucide-react";


/* Seguridad / sesion */
export {
  LockKeyhole as IconPassword,
  LogIn as IconLogin,
  LogOut as IconLogout,
} from "lucide-react";


/* Fechas / dinero */
export {
  CalendarDays as IconFecha,
  CircleDollarSign as IconCosto,
} from "lucide-react";


export const ERP_ICON = {
  sizeXs: 14,
  sizeSm: 16,
  sizeMd: 18,
  sizeLg: 20,
  sizeXl: 22,
  strokeWidth: 1.8,
} as const;

/* ERP ICON BANK EXTENSION */

export {
  ChevronLeft as IconAnterior,
  ChevronRight as IconSiguiente,
  Menu as IconMenu,
  PackageSearch as IconStockBuscar,
  PackagePlus as IconProductoAgregar,
} from "lucide-react";

/* Metricas ERP */
export {
  Hash as IconCantidad,
} from "lucide-react";

export type { LucideIcon } from "lucide-react";

/* NAVEGACION ERP COMPLEMENTARIA */
export {
  RefreshCcw as IconReposiciones,
  TriangleAlert as IconMaar,
} from "lucide-react";

/* Iconos funcionales complementarios */
export {
  ExternalLink as IconExternalLink,
  Paperclip as IconAdjunto,
  FileSearch as IconDocumentoBuscar,
  WalletCards as IconContabilidad,
  Clock3 as IconPendiente,
  FileCheck2 as IconDocumentoValidado,
  FileClock as IconDocumentoPendiente,
  Construction as IconConstruccion,
} from "lucide-react";
