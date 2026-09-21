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

import {
  ModulePlaceholder,
} from "./pages/ModulePlaceholder";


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

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route
            path="/login"
            element={
              <LoginPage />
            }
          />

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
                        <div className="app-route-loading">
                          Cargando...
                        </div>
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
                        <div className="app-route-loading">
                          Cargando...
                        </div>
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
                        <div className="app-route-loading">
                          Cargando...
                        </div>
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
                        <div className="app-route-loading">
                          Cargando...
                        </div>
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
                        <div className="app-route-loading">
                          Cargando...
                        </div>
                      }
                    >
                      <EntregasPage />
                    </Suspense>
                  }
                />

                <Route
                  path="/almacen/devoluciones"
                  element={
                    <Suspense
                      fallback={
                        <div className="app-route-loading">
                          Cargando...
                        </div>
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
                        <div className="app-route-loading">
                          Cargando...
                        </div>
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
                        <div className="app-route-loading">
                          Cargando...
                        </div>
                      }
                    >
                      <InventarioFisicoPage />
                    </Suspense>
                  }
                />


                <Route
                  path="/hse/epp"
                  element={
                    <ModulePlaceholder
                      title="EPP"
                      description="Dotaciones y control de equipos de protección personal."
                    />
                  }
                />

                <Route
                  path="/hse/trabajadores"
                  element={
                    <ModulePlaceholder
                      title="Trabajadores"
                      description="Maestro de personal utilizado por EPP y MAAR."
                    />
                  }
                />

                <Route
                  path="/hse/matrices"
                  element={
                    <ModulePlaceholder
                      title="Matrices EPP"
                      description="Requerimientos de EPP por cargo."
                    />
                  }
                />

                <Route
                  path="/hse/activos"
                  element={
                    <ModulePlaceholder
                      title="Activos HSE"
                      description="Botiquines, extintores y kits antiderrame."
                    />
                  }
                />

                <Route
                  path="/hse/inspecciones"
                  element={
                    <ModulePlaceholder
                      title="Inspecciones HSE"
                      description="Inspecciones, checklist y trazabilidad de activos."
                    />
                  }
                />

                <Route
                  path="/hse/reposiciones"
                  element={
                    <ModulePlaceholder
                      title="Reposiciones HSE"
                      description="Reposiciones de insumos consumibles HSE."
                    />
                  }
                />

                <Route
                  path="/maar"
                  element={
                    <ModulePlaceholder
                      title="MAAR"
                      description="Observaciones, acciones, seguimientos y evidencias de seguridad."
                    />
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
                        <div className="app-route-loading">
                          Cargando...
                        </div>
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
                    <ModulePlaceholder
                      title="Auditoría"
                      description="Trazabilidad de accesos y acciones realizadas en el sistema."
                    />
                  }
                />

                <Route
                  path="/administracion"
                  element={
                    <ModulePlaceholder
                      title="Administración"
                      description="Usuarios, roles y configuración general."
                    />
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
