import { useCallback, useEffect, useState } from "react";
import { obtenerStock } from "../api/stock";
import { mensajeApi } from "../api/client";
import { useLecturaStock } from "../hooks/useModulosOrganizacion";
import type { StockListado } from "../types/stock";
import { ErpPageHeader, ErpState } from "../components/erp/ErpFeedback";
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

  const lecturaStock = useLecturaStock();
  const canViewStock = !!usuario && ['ADMIN', 'ALMACEN', 'CONSULTA'].includes(usuario.rol) && lecturaStock === true;
  const [stock, setStock] = useState<StockListado | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    if (!canViewStock) return;
    setLoading(true); setError(null);
    try { setStock(await obtenerStock({ pagina: 1, limite: 1 })); }
    catch (failure) { setError(mensajeApi(failure, 'No se pudieron obtener los indicadores del almacén.')); }
    finally { setLoading(false); }
  }, [canViewStock]);
  useEffect(() => { void load(); }, [load]);
  if (!usuario) {
    return null;
  }

  const visibles =
    modulos.filter(
      (modulo) =>
        modulo.roles.includes(
          usuario.rol
        )
    ).map(modulo => modulo.path === '/almacen/stock' && lecturaStock === false ? { ...modulo, path: '/almacen/movimientos' } : modulo);

  return (
    <div className="page-stack">
      <ErpPageHeader title={`Hola, ${usuario.nombre}`} module="Panel principal"
        description="Tu espacio de trabajo: consulta existencias y continúa tus operaciones."
        actions={canViewStock && <button className="erp-button" type="button" disabled={loading} onClick={() => void load()}>{loading ? 'Actualizando…' : 'Actualizar indicadores'}</button>} />
      <section className="dashboard-summary" aria-label="Resumen de acceso">
        <article className="summary-card"><span>Módulos para tu rol</span><strong>{visibles.length}</strong><small>Accesos del perfil {usuario.rol}</small></article>
        <article className="summary-card"><span>Usuario</span><strong className="summary-status">{usuario.nombre}</strong><small>{usuario.username}</small></article>
        <article className="summary-card"><span>Empresa de la sesión</span><strong className="summary-status">{usuario.tenant_id ? `#${usuario.tenant_id}` : 'Asignada'}</strong><small>Identidad recibida del servidor</small></article>
      </section>
      {canViewStock && <section className="dashboard-stock" aria-label="Indicadores de stock">
        <div className="section-heading"><div><h2>Situación del almacén</h2><p>Existencias físicas de todos los almacenes accesibles para tu sesión.</p></div><Link className="erp-button" to="/almacen/stock">Consultar stock</Link></div>
        {loading && !stock ? <ErpState kind="loading" title="Cargando indicadores…" /> : error ? <ErpState kind="error" title="Indicadores no disponibles" description={error} onRetry={() => void load()} /> : stock &&
          <div className="dashboard-summary">
            <article className="summary-card"><span>Valor del inventario</span><strong>{new Intl.NumberFormat('es-PE', { style: 'currency', currency: 'PEN' }).format(Number(stock.valor_inventario))}</strong><small>Lotes con saldo actual</small></article>
            <article className="summary-card"><span>Productos por almacén</span><strong>{stock.total}</strong><small>Registros en el alcance consultado</small></article>
            <article className="summary-card"><span>Requieren reposición</span><strong>{stock.productos_bajo_minimo}</strong><small>Bajo el mínimo configurado</small></article>
          </div>}
      </section>}
      <section className="dashboard-quick-actions" aria-label="Acciones frecuentes">
        {['ADMIN', 'ALMACEN'].includes(usuario.rol) && <><Link className="erp-button erp-button-primary" to="/almacen/compras">Registrar compra</Link><Link className="erp-button" to="/almacen/entregas">Registrar entrega</Link><Link className="erp-button" to="/almacen/devoluciones">Registrar devolución</Link></>}
        {usuario.rol === 'ADMIN' && <Link className="erp-button" to="/administracion">Administrar proyectos y usuarios</Link>}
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
