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

import {
  StockPage,
} from "./pages/StockPage";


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
                    <StockPage />
                  }
                />

                <Route
                  path="/almacen/movimientos"
                  element={
                    <ModulePlaceholder
                      title="Movimientos"
                      description="Historial trazable de operaciones de almacén."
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
                    ]}
                  />
                }
              >
                <Route
                  path="/almacen/compras"
                  element={
                    <ModulePlaceholder
                      title="Compras"
                      description="Registro de ingresos, costos y lotes."
                    />
                  }
                />

                <Route
                  path="/almacen/entregas"
                  element={
                    <ModulePlaceholder
                      title="Entregas"
                      description="Salida de materiales con consumo FIFO."
                    />
                  }
                />

                <Route
                  path="/almacen/devoluciones"
                  element={
                    <ModulePlaceholder
                      title="Devoluciones"
                      description="Registro de devoluciones y retorno de stock."
                    />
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
                    <ModulePlaceholder
                      title="Documentos"
                      description="Control documentario de compras y revisión contable."
                    />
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
