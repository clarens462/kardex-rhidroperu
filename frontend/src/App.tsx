import { CambiarClavePage } from './pages/CambiarClavePage';
import {
  lazy,
  Suspense,
} from "react";

import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
} from "react-router-dom";

import "./App.css";
import { ErpState } from "./components/erp/ErpFeedback";

import {
  AuthProvider,
} from "./auth/AuthContext";

import {
  AppShell,
} from "./components/AppShell";

import {
  ProtectedRoute,
} from "./components/ProtectedRoute";

import {
  DashboardPage,
} from "./pages/DashboardPage";

import {
  LoginPage,
} from "./pages/LoginPage";



const StockPage = lazy(() =>
  import("./pages/StockPage").then(
    (module) => ({
      default: module.StockPage,
    }),
  ),
);

const ComprasPage = lazy(() =>
  import("./pages/ComprasPage").then(
    (module) => ({
      default: module.ComprasPage,
    }),
  ),
);

const EntregasPage = lazy(() =>
  import("./pages/EntregasPage").then(
    (module) => ({
      default: module.EntregasPage,
    }),
  ),
);

const GuiasRemisionPage = lazy(() =>
  import("./pages/GuiasRemisionPage").then(
    (module) => ({
      default: module.GuiasRemisionPage,
    }),
  ),
);

const DevolucionesPage = lazy(() =>
  import("./pages/DevolucionesPage"),
);

const AjustesPage = lazy(() =>
  import("./pages/AjustesPage"),
);

const InventarioFisicoPage = lazy(() =>
  import("./pages/InventarioFisicoPage"),
);


const MovimientosPage = lazy(() =>
  import("./pages/MovimientosPage").then(
    (module) => ({
      default: module.MovimientosPage,
    }),
  ),
);
const AuditoriaPage = lazy(() => import('./pages/AuditoriaPage').then(module=>({default:module.AuditoriaPage})));


const ReportesPage = lazy(() =>
  import("./pages/ReportesPage").then(
    (module) => ({
      default: module.ReportesPage,
    }),
  ),
);


const DocumentosPage = lazy(() =>
  import("./pages/DocumentosPage").then(
    (module) => ({
      default: module.DocumentosPage,
    }),
  ),
);

const AdministracionPage = lazy(() => import("./pages/AdministracionPage").then(module => ({ default: module.AdministracionPage })));
const PerfilEmpresaPage = lazy(() => import('./pages/PerfilEmpresaPage').then(module => ({ default: module.PerfilEmpresaPage })));
const ConfiguracionEntregasPage = lazy(() => import('./pages/ConfiguracionEntregasPage').then(module => ({ default: module.ConfiguracionEntregasPage })));
const GreConfiguracionPage = lazy(() => import('./pages/GreConfiguracionPage').then(module => ({ default: module.GreConfiguracionPage })));
const MaestrosEmpresasPage = lazy(() => import('./pages/MaestrosEmpresasPage').then(module => ({ default: module.MaestrosEmpresasPage })));
// UAT-010: Áreas de la empresa reemplaza a «Áreas de requerimiento» (la configuración de requerimientos vive en sus pestañas de Abastecimiento).
const MaestrosAreasPage = lazy(() => import('./pages/MaestrosAreasPage').then(module => ({ default: module.MaestrosAreasPage })));
const GreExternasPage = lazy(() => import('./pages/GreExternasPage').then(module => ({ default: module.GreExternasPage })));
const MaestrosAlmacenesPage = lazy(() => import('./pages/MaestrosAlmacenesPage').then(module => ({ default: module.MaestrosAlmacenesPage })));
const MaestrosTransportePage = lazy(() => import('./pages/MaestrosTransportePage').then(module => ({ default: module.MaestrosTransportePage })));
const ConfiguracionAlmacenesPage = lazy(() => import('./pages/ConfiguracionAlmacenesPage').then(module => ({ default: module.ConfiguracionAlmacenesPage })));
const MaestrosProductosPage = lazy(() => import('./pages/MaestrosProductosPage').then(module => ({ default: module.MaestrosProductosPage })));
const MaestrosProveedoresPage = lazy(() => import('./pages/MaestrosProveedoresPage').then(module => ({ default: module.MaestrosProveedoresPage })));
const MaestrosUnidadesPage = lazy(() => import('./pages/MaestrosUnidadesPage').then(module => ({ default: module.MaestrosUnidadesPage })));
const MaestrosProyectosPage = lazy(() => import('./pages/MaestrosProyectosPage').then(module => ({ default: module.MaestrosProyectosPage })));
const ConfiguracionProductosPage = lazy(() => import('./pages/ConfiguracionProductosPage').then(module => ({ default: module.ConfiguracionProductosPage })));
const TrabajadoresPage = lazy(() => import("./pages/TrabajadoresPage").then(module => ({ default: module.TrabajadoresPage })));
const MatricesHsePage = lazy(() => import("./pages/MatricesHsePage").then(module => ({ default: module.MatricesHsePage })));
const EppPage = lazy(() => import("./pages/EppPage").then(module => ({ default: module.EppPage })));
const ActivosHsePage = lazy(() => import("./pages/ActivosHsePage").then(module => ({ default: module.ActivosHsePage })));
const InspeccionesHsePage = lazy(() => import("./pages/InspeccionesHsePage").then(module => ({ default: module.InspeccionesHsePage })));
const ReposicionesHsePage = lazy(() => import("./pages/ReposicionesHsePage").then(module => ({ default: module.ReposicionesHsePage })));
const MaarPage = lazy(() => import("./pages/MaarPage").then(module => ({ default: module.MaarPage })));
const PortalProveedor = lazy(() => import('./pages/PortalProveedor').then(module => ({ default: module.PortalProveedor })));
const PortalInicio = lazy(() => import('./pages/PortalProveedor').then(module => ({ default: module.PortalInicio })));
const PortalOrdenes = lazy(() => import('./pages/PortalProveedor').then(module => ({ default: module.PortalOrdenes })));
const PortalEmpresa = lazy(() => import('./pages/PortalProveedor').then(module => ({ default: module.PortalEmpresa })));
const PortalPendiente = lazy(() => import('./pages/PortalProveedor').then(module => ({ default: module.PortalPendiente })));

const RolesPage = lazy(() => import('./pages/RolesPage').then(module => ({ default: module.RolesPage })));

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route element={<ProtectedRoute roles={['PROVEEDOR']} />}>
            <Route path="/proveedor" element={<Suspense fallback={<ErpState kind="loading" title="Cargando portal…" />}><PortalProveedor /></Suspense>}>
              <Route index element={<PortalInicio />} />
              <Route path="solicitudes" element={<PortalPendiente tipo="solicitudes" />} />
              <Route path="cotizaciones" element={<PortalPendiente tipo="cotizaciones" />} />
              <Route path="ordenes" element={<PortalOrdenes />} />
              <Route path="empresa" element={<PortalEmpresa />} />
              <Route path="*" element={<Navigate to="/proveedor" replace />} />
            </Route>
          </Route>
          <Route
            path="/login"
            element={
              <LoginPage />
            }
          />
          <Route path="/cambiar-clave" element={<CambiarClavePage />} />

          <Route
            element={
              <ProtectedRoute />
            }
          >
            <Route
              element={
                <AppShell />
              }
            >
              <Route path="/administracion/roles/:rolId?" element={<Suspense fallback={<ErpState kind="loading" title="Cargando roles…" />}><RolesPage /></Suspense>} />
              <Route element={<ProtectedRoute roles={['ADMIN', 'ALMACEN']} />}>
                <Route path="/maestros/unidades" element={<Suspense fallback={<ErpState kind="loading" title="Cargando unidades…" />}><MaestrosUnidadesPage /></Suspense>} />
                <Route path="/configuracion-inicial/productos" element={<Suspense fallback={<ErpState kind="loading" title="Cargando configuración inicial…" />}><ConfiguracionProductosPage /></Suspense>} />
                <Route path="/administracion/perfil" element={<Suspense fallback={<ErpState kind="loading" title="Cargando perfil empresarial…" />}><PerfilEmpresaPage /></Suspense>} />
                {/* Alta SUNAT GRE por empresa; el servidor autoriza (ADMIN configura, operadores GRE consultan) y nunca devuelve secretos. */}
                <Route path="/administracion/empresas/sunat-gre" element={<Suspense fallback={<ErpState kind="loading" title="Cargando conexión SUNAT GRE…" />}><GreConfiguracionPage /></Suspense>} />
                <Route path="/configuracion-inicial" element={<Suspense fallback={<ErpState kind="loading" title="Cargando configuración…" />}><ConfiguracionAlmacenesPage /></Suspense>} />
              </Route>
              <Route element={<ProtectedRoute roles={['ADMIN', 'ALMACEN', 'HSE', 'CONTABILIDAD', 'CONSULTA']} />}>
                <Route path="/maestros/empresas" element={<Suspense fallback={<ErpState kind="loading" title="Cargando empresas…" />}><MaestrosEmpresasPage /></Suspense>} />
                <Route path="/maestros/areas" element={<Suspense fallback={<ErpState kind="loading" title="Cargando áreas…" />}><MaestrosAreasPage /></Suspense>} />
                <Route path="/maestros/areas-requerimiento" element={<Navigate to="/maestros/areas" replace />} />
                <Route path="/almacen/gre-externas" element={<Suspense fallback={<ErpState kind="loading" title="Cargando guías…" />}><GreExternasPage /></Suspense>} />
                <Route path="/maestros/almacenes" element={<Suspense fallback={<ErpState kind="loading" title="Cargando almacenes…" />}><MaestrosAlmacenesPage /></Suspense>} />
                <Route path="/maestros/transporte" element={<Suspense fallback={<ErpState kind="loading" title="Cargando transporte…" />}><MaestrosTransportePage /></Suspense>} />
                <Route path="/maestros/productos" element={<Suspense fallback={<ErpState kind="loading" title="Cargando productos…" />}><MaestrosProductosPage /></Suspense>} />
                <Route path="/maestros/proveedores" element={<Suspense fallback={<ErpState kind="loading" title="Cargando proveedores…" />}><MaestrosProveedoresPage /></Suspense>} />
                <Route path="/maestros/trabajadores" element={<Suspense fallback={<ErpState kind="loading" title="Cargando trabajadores…" />}><TrabajadoresPage /></Suspense>} />
                <Route path="/maestros/cargos" element={<Suspense fallback={<ErpState kind="loading" title="Cargando cargos…" />}><TrabajadoresPage /></Suspense>} />
                <Route path="/maestros/proyectos" element={<Suspense fallback={<ErpState kind="loading" title="Cargando proyectos y obras…" />}><MaestrosProyectosPage /></Suspense>} />
              </Route>
              <Route
                path="/dashboard"
                element={
                  <DashboardPage />
                }
              />

              <Route
                element={
                  <ProtectedRoute
                    roles={[
                      "ADMIN",
                      "ALMACEN",
                      "CONSULTA",
                    ]}
                  />
                }
              >
                <Route
                  path="/almacen/stock"
                  element={
                    <Suspense
                      fallback={
                        <ErpState kind="loading" title="Cargando módulo…" description="Preparando la información de tu sesión." />
                      }
                    >
                      <StockPage />
                    </Suspense>
                  }
                />


                <Route
                  path="/almacen/movimientos"
                  element={
                    <Suspense
                      fallback={
                        <div className="screen-center">
                          <div className="loader" />
                          <p>Cargando movimientos...</p>
                        </div>
                      }
                    >
                      <MovimientosPage />
                    </Suspense>
                  }
                />

                <Route
                  path="/almacen/reportes"
                  element={
                    <Suspense
                      fallback={
                        <ErpState kind="loading" title="Cargando módulo…" description="Preparando la información de tu sesión." />
                      }
                    >
                      <ReportesPage />
                    </Suspense>
                  }
                />
              </Route>

              <Route
                element={
                  <ProtectedRoute
                    roles={[
                      "ADMIN",
                      "ALMACEN",
                    ]}
                  />
                }
              >

                <Route
                  path="/almacen/inventario-fisico"
                  element={
                    <Suspense
                      fallback={
                        <ErpState kind="loading" title="Cargando módulo…" description="Preparando la información de tu sesión." />
                      }
                    >
                      <InventarioFisicoPage />
                    </Suspense>
                  }
                />

                <Route
                  path="/almacen/compras"
                  element={
                    <Suspense
                      fallback={
                        <ErpState kind="loading" title="Cargando módulo…" description="Preparando la información de tu sesión." />
                      }
                    >
                      <ComprasPage />
                    </Suspense>
                  }
                />

                <Route
                  path="/almacen/entregas"
                  element={
                    <Suspense
                      fallback={
                        <ErpState kind="loading" title="Cargando módulo…" description="Preparando la información de tu sesión." />
                      }
                    >
                      <EntregasPage />
                    </Suspense>
                  }
                />

                <Route
                  path="/almacen/guias"
                  element={
                    <Suspense
                      fallback={
                        <ErpState kind="loading" title="Cargando módulo…" description="Preparando la información de tu sesión." />
                      }
                    >
                      <GuiasRemisionPage />
                    </Suspense>
                  }
                />

                <Route
                  path="/almacen/devoluciones"
                  element={
                    <Suspense
                      fallback={
                        <ErpState kind="loading" title="Cargando módulo…" description="Preparando la información de tu sesión." />
                      }
                    >
                      <DevolucionesPage />
                    </Suspense>
                  }
                />

                <Route
                  path="/almacen/ajustes"
                  element={
                    <Suspense
                      fallback={
                        <ErpState kind="loading" title="Cargando módulo…" description="Preparando la información de tu sesión." />
                      }
                    >
                      <AjustesPage />
                    </Suspense>
                  }
                />
              </Route>

              <Route
                element={
                  <ProtectedRoute
                    roles={[
                      "ADMIN",
                      "HSE",
                    ]}
                  />
                }
              >
                <Route
                  path="/hse/inventario-fisico"
                  element={
                    <Suspense
                      fallback={
                        <ErpState kind="loading" title="Cargando módulo…" description="Preparando la información de tu sesión." />
                      }
                    >
                      <InventarioFisicoPage />
                    </Suspense>
                  }
                />


                <Route
                  path="/hse/epp"
                  element={
                    <Suspense fallback={<ErpState kind="loading" title="Cargando equipos de protección…" />}><EppPage /></Suspense>
                  }
                />

                <Route
                  path="/hse/trabajadores"
                  element={
                    <Suspense fallback={<ErpState kind="loading" title="Cargando personal…" />}>
                      <TrabajadoresPage />
                    </Suspense>
                  }
                />

                <Route
                  path="/hse/matrices"
                  element={
                    <Suspense fallback={<ErpState kind="loading" title="Cargando matrices EPP…" />}><MatricesHsePage /></Suspense>
                  }
                />

                <Route
                  path="/hse/activos"
                  element={
                    <Suspense fallback={<ErpState kind="loading" title="Cargando activos HSE…" />}><ActivosHsePage /></Suspense>
                  }
                />

                <Route
                  path="/hse/inspecciones"
                  element={
                    <Suspense fallback={<ErpState kind="loading" title="Cargando inspecciones HSE…" />}><InspeccionesHsePage /></Suspense>
                  }
                />

                <Route
                  path="/hse/reposiciones"
                  element={
                    <Suspense fallback={<ErpState kind="loading" title="Cargando reposiciones HSE…" />}><ReposicionesHsePage /></Suspense>
                  }
                />

                <Route
                  path="/maar"
                  element={
                    <Suspense fallback={<ErpState kind="loading" title="Cargando reportes MAAR…" />}><MaarPage /></Suspense>
                  }
                />
              </Route>

              <Route
                element={
                  <ProtectedRoute
                    roles={[
                      "ADMIN",
                      "ALMACEN",
                      "HSE",
                      "CONTABILIDAD",
                    ]}
                  />
                }
              >
                <Route
                  path="/documentos"
                  element={
                    <Suspense
                      fallback={
                        <ErpState kind="loading" title="Cargando módulo…" description="Preparando la información de tu sesión." />
                      }
                    >
                      <DocumentosPage />
                    </Suspense>
                  }
                />
              </Route>

              <Route
                element={
                  <ProtectedRoute
                    roles={[
                      "ADMIN",
                    ]}
                  />
                }
              >
                <Route
                  path="/auditoria"
                  element={
                    <Suspense fallback={<ErpState kind="loading" title="Cargando auditoría…" />}><AuditoriaPage/></Suspense>
                  }
                />

                {/* UAT-007: política de aprobación interna de entregas; el servidor vuelve a exigir la autoridad administrativa. */}
                <Route path="/administracion/entregas" element={<Suspense fallback={<ErpState kind="loading" title="Cargando configuración de entregas…" />}><ConfiguracionEntregasPage /></Suspense>} />

                <Route
                  path="/administracion"
                  element={
                    <Suspense fallback={<ErpState kind="loading" title="Cargando administración…" />}>
                      <AdministracionPage />
                    </Suspense>
                  }
                />
              </Route>
            </Route>
          </Route>

          <Route
            path="/"
            element={
              <Navigate
                to="/dashboard"
                replace
              />
            }
          />

          <Route
            path="*"
            element={
              <Navigate
                to="/dashboard"
                replace
              />
            }
          />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
