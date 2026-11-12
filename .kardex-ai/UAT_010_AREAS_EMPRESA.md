# UAT-010: Áreas de la empresa

Estado: **CANDIDATO en rama aislada** `feat/uat-010-areas`, worktree `D:/KardexFixUAT010`.
- Base: `329b3eb`, HEAD confirmado de UAT-009B (UAT-001..009B).
- Commits locales, sin push ni merge.
- No integrado en OWNER_UAT 5230, que no se tocó.

Instancia de aceptación: `DEV_UAT010_AREAS`, http://127.0.0.1:5301/maestros/areas, con datos 100 % ficticios.
- Guía: `D:\KardexDevUAT010\GUIA_UAT010.md`.

Diseño aprobado: prototipo definitivo HYBRID V2 (`D:\KardexUAT010Propuesta`), con las tres correcciones obligatorias de la aprobación visual.

## 1. Qué se implementó

**Reutiliza lo existente.** No hay tablas nuevas de áreas ni otro motor de permisos.
- `areas_organizacionales` pasa a ser el maestro **«Áreas de la empresa»**. Ya era por organización y ya la llevaban los usuarios.
- `areas_requerimiento` sigue siendo la configuración de requerimientos, con un vínculo manual 1:1 al área.
- Los permisos siguen en `asignaciones_permiso` y `evaluar_permiso`. Las aprobaciones de compras, entregas y GRE no cambian.

**Menú:** Maestros → **Áreas de la empresa** (`/maestros/areas`) reemplaza a «Áreas de requerimiento». La ruta anterior redirige a la nueva.

### Migración aditiva `c0d1e2f3a4b5` (sobre `b9d0e1f2a3b4`)

| Cambio | Detalle |
|---|---|
| `areas_organizacionales` | `descripcion`, `area_superior_id` y `responsable_trabajador_id`, todas nulas. FK compuestas con `tenant_id`. `CHECK` contra la autorreferencia y disparador contra ciclos y más de 5 niveles, con candado por organización |
| `trabajadores.area_organizacional_id` | Nula, FK compuesta con la organización. Un disparador impide asignar un área inactiva o la técnica de proveedores. El texto libre `trabajadores.area` se conserva y **nunca** se convierte en área |
| `areas_requerimiento.area_organizacional_id` | Nula, FK compuesta e índice único parcial: una configuración pertenece a una sola área |
| Permisos `areas.ver` y `areas.gestionar` | Alcance `tenant`. Catálogo de 141 permisos |
| Concesión inicial | `areas.ver` al **rol ADMIN** de cada organización: hoy el rol ADMIN ya ve las áreas por `usuarios.crear`.<br>`areas.gestionar` **solo** como concesión personal RESTRICTED a quien hoy gestiona áreas: ADMIN activo con `almacenes.editar` efectivo para su organización. Nunca al rol.<br>Una fila de auditoría `CONCESION_INICIAL_AREAS` por organización |
| Datos | Ninguna asignación automática de personas, configuraciones ni jerarquías |
| `downgrade` | Quita solo lo agregado. Si los permisos nuevos ya se usan en otra parte, la base lo impide y se detiene |

**Instalación limpia** (`install_clean.py`):
- `areas.ver` se suma al rol ADMIN mediante `ROLE_PERMISSION_PAIRS_UAT010`. La matriz aprobada del bootstrap no se toca.
- `areas.gestionar` se suma a las concesiones del administrador inicial, restringida a su organización.
- Resultado: exactamente un gestor.

### Backend

- **`services/areas_organizacionales.py`:**
  - **Ver** exige `areas.ver` o `areas.gestionar`.
  - **Gestionar** exige rol ADMIN y `areas.gestionar`.
  - **Configurar requerimientos** exige además el guardián existente: ADMIN y `almacenes.editar`.
  - Rol PROVEEDOR o módulo sin aislamiento empresarial: sin acceso.
- **`api/areas_organizacionales.py`** (`/api/areas`):
  - todos los modelos usan `extra='forbid'` y la organización sale siempre de la sesión;
  - cada escritura va en una transacción: confirma todo o revierte todo.
- **Reglas:**

| Tema | Regla |
|---|---|
| Código | Único por organización: la restricción decide ante altas simultáneas. Fijo después de crearlo. `ADMINISTRACION` y `PROVEEDORES_EXTERNOS` están reservados |
| Área inicial `ADMINISTRACION` | Solo cambian el nombre y la descripción. No se desactiva mientras tenga usuarios activos |
| Área técnica `PROVEEDORES_EXTERNOS` | Oculta por defecto. No se edita ni se desactiva, y no admite trabajadores, requerimientos ni cuentas que no sean de proveedor |
| Jerarquía | Superior activa y de la misma organización. Sin ciclos y con hasta 5 niveles; lo comprueban el servicio y la base |
| Trabajadores | Asignación expresa, de 1 a 200 por vez, solo activos. El reintento es idempotente. Mover de otra área queda auditado con el área anterior. El responsable no se puede quitar sin cambiarlo antes |
| Usuarios | Cambiar de área exige ADMIN y `areas.gestionar`. Nunca sobre la propia cuenta, nunca una cuenta PROVEEDOR, nunca hacia un área inactiva o técnica. Se bloquea si la cuenta tiene subunidades. **No cambia el rol, los proyectos ni las concesiones** |
| Desactivar | Se comprueba con el área bloqueada (`FOR UPDATE`) en la misma transacción. Bloquean: usuarios activos, **trabajadores activos** (corrección A), subáreas activas, subunidades activas y requerimientos pendientes. Exige un motivo, que va a auditoría. Cierra la configuración vinculada (`habilitada=false`) |
| Después de desactivar | Una configuración de un área inactiva no se puede rehabilitar (guarda en `areas_requerimiento.editar`). Los trabajadores inactivos conservan su área en el historial |
| Configuración de requerimientos | Se crea desde el área o se **vincula** una existente sin área, sin sugerencias por nombre. Los requerimientos históricos no cambian |
| Permisos efectivos | Solo lectura. Es el resultado del motor actual por permiso: rol, concesión personal y alcances. Muestra el área con «0 permisos» y el bloqueo de sesión si lo hay |

### Frontend

- `pages/MaestrosAreasPage.tsx` y `.css`, y `components/areas/AreasDialogos.tsx`: implementan el diseño aprobado.
- **Indicadores:** son botones que filtran o abren su detalle.
- **Listado:**
  - organización en verde azulado y abastecimiento en índigo;
  - **trabajadores y usuarios en columnas separadas** (corrección C).
- **Panel lateral:** cuatro pestañas en dos grupos.
- **Diálogos:** nativos y modales, con el foco retenido y Escape para cerrar.
- **«Solo usuarios de esta área»:** se muestra **deshabilitada**, con su explicación (corrección B).
- **Móvil:**
  - indicadores compactos 2 × 2, solo cifra y nombre; el detalle queda en el nombre accesible (corrección C);
  - listado en tarjetas y diálogos a pantalla completa.
- **Anchos medianos** (≤ 1180 px) con el panel abierto: el listado pasa a tarjetas y la página tiene un solo scroll.
- **Solo lectura** (`areas.ver` sin `areas.gestionar`): sin botones de crear, editar ni desactivar, y con los interruptores deshabilitados.
- **Sin `areas.ver`:** la entrada no aparece en el menú.

## 2. Corrección B: ¿se puede eludir un catálogo pidiendo a nombre de otra área?

**Sí, pero no es una elusión de permisos.** Es el contrato vigente y quedó documentado y probado.
- El catálogo restringido pertenece a la **configuración del área**, no a la persona.
- Cualquier usuario con `requerimientos.crear` elige cualquier configuración habilitada. Lo concede la matriz actual a ADMIN, ALMACEN, HSE, CONTABILIDAD y CONSULTA.
- Por eso, un producto fuera de la lista de OPERACIONES se puede pedir por ALMACEN si ALMACEN tiene el catálogo abierto. Lo reproduce el caso `otra_area_con_catalogo_abierto_permitida_por_diseno`.
- No se saltea ningún control existente: hoy no existe ninguna regla que ligue a una persona con un área de requerimientos.
- Cerrar ese hueco **es** la opción «Solo usuarios de esta área». Queda **deshabilitada** hasta implementar y probar su autorización en el backend, con aprobación propia.
- No se cambió ningún permiso.

**Lo que sí se verificó, sin encontrar vulnerabilidades reproducibles:**

| Caso | Resultado |
|---|---|
| Producto fuera de la lista de un catálogo restringido | 422 |
| Lista vacía | No autoriza nada (422) |
| Almacén no asociado | 422 |
| Configuración de un área desactivada | 422 |
| Configuración de otra organización | 422 por el filtro de organización del ORM, y no aparece en los catálogos |
| Asociar la configuración de otra organización a un almacén propio | Lo rechaza la base (`mt07_references`) |
| Proveedor | 403 |
| Concesión RESTRICTED de `requerimientos.crear` con alcance de almacén | Falla cerrada en el motor (`RESOURCE_CONTEXT_REQUIRED`/`RESOURCE_TYPE_UNDECLARED`): no amplía nada |

**Riesgo residual (documentado, no corregido):** `crear_requerimiento` no bloquea la fila de la configuración.
- Un requerimiento creado en el mismo instante en que se desactiva el área podría quedar pendiente en una configuración ya cerrada.
- Su efecto se limita a un requerimiento pendiente visible, que se atiende o se anula.
- Corregirlo exige tocar el servicio de requerimientos, que está fuera del alcance aprobado.

## 3. Pruebas

| Suite | Resultado |
|---|---|
| Migración con históricos, `migracion_historica_uat010.py` | **29/29**. Copia de la base de 5301 en `b9d0e1f2a3b4`, con semillas demo, UAT-009, UAT-009B e histórico UAT-010 (14 trabajadores con texto libre, inactivos y 3 configuraciones).<br>Ninguna fila de negocio cambia; nada se asigna por texto. **Permisos efectivos de todos los usuarios con el motor real**: la única diferencia es `areas.ver` para las cuentas con rol ADMIN y `areas.gestionar` para `admin.uat`. `admin2.uat`, ADMIN sin `almacenes.editar`, no gestiona.<br>Guardas de la base (organización cruzada, ciclos, área técnica o inactiva, vínculo doble) y `downgrade`/`upgrade`, con permisos idénticos al volver |
| Instalación limpia, `instalacion_limpia_uat010.py` | **13/13**. Cabeza `c0d1e2f3a4b5` y 141 permisos. Solo las 2 áreas del sistema (ninguna comercial). `areas.ver` solo en el rol ADMIN (121) y un único gestor inicial RESTRICTED. Configuraciones del cliente sin área, guardas presentes y auditoría |
| Aceptación API, `aceptacion_uat010.py` | **90/90**. Permisos por rol (sin sesión, proveedor, solo lectura); crear y editar; duplicados y reservados; jerarquía, ciclo y profundidad; **alta concurrente** con un solo ganador; trabajadores (reintento idempotente, mover, inactivos, área técnica o inactiva, mezcla inválida sin escritura, texto libre intacto); usuarios (cambio, propio, proveedor, **el área no otorga permisos**); desactivación segura (bloqueos, motivo, reasignar, inactivos conservan el área, **desactivar y asignar en paralelo** sin inconsistencias); configuración (vincular, crear, doble, sin `almacenes.editar`); catálogos (investigación B); **aislamiento** con una segunda organización ficticia; auditoría; **permisos efectivos de todos idénticos** al final; red solo local |
| E2E navegador, `e2e_uat010.cjs` | **53/53**. Los cuatro recorridos, desactivación con reasignación, solo lectura, sin acceso y ruta anterior. Teclado: fila con Enter, pestañas con flechas, foco retenido en los diálogos, Escape devuelve el foco. Sin desbordes, textos cortados, controles sin nombre, ids duplicados ni errores JS a 1440, 1280, 1024 y 390 px. Auditor de scroll de UAT-003 sin hallazgos |
| Regresión UAT-009B y UAT-009 | API **54/54** y **17/17**. E2E de Reportes **70/70** |
| Recorrido de scroll UAT-003, con `/maestros/areas` | **172 pantallas, 0 hallazgos, 0 errores** |
| `pytest` del backend, `pytest_uat010.py` | `test_commercial_bootstrap` **PASS** (ADMIN 121 y 18 concesiones iniciales), `test_permission_route_batch_v1` **21/21**. Las demás, en la sección 6 |
| `tsc -p tsconfig.app.json`, `py_compile` | OK |
| Contrato sucesor candidato, resellado | 161 archivos, invariantes V10 PASS, controles propios **174/174** (23 nuevos de UAT-010). Sigue `CANDIDATO`, inactivo y sin gate |
| Gate V6, `validate-state --static-only --negative-controls` | FAIL `OFFICIAL_SUCCESSOR_SOURCE_CHANGED: gre5e/outbox_pg.py`. Es **idéntico en la base 329b3eb**, por diseño en las ramas V10, y este cambio no toca ese archivo |

**Aviso del entorno de prueba.** El antivirus local inyecta un script (`gc.kis.v2.scr.kaspersky-labs.com`) en las páginas del navegador de prueba.
- No es una petición de Kardex.
- El E2E lo registra aparte y no lo cuenta como red externa de la aplicación.
- La API solo contactó 127.0.0.1, según `logs/red_api.jsonl`.

## 4. Archivos

- **Backend:**
  - migración `c0d1e2f3a4b5_areas_organizacionales_uat010.py`;
  - `services/areas_organizacionales.py` y `api/areas_organizacionales.py`;
  - modelos: `authorization.py`, `trabajador.py` y `requerimiento.py`, con columnas nulas. Las FK compuestas viven en la base y no se declaran en el ORM para no alterar el grafo de fronteras de `proyecto_scope`;
  - `services/areas_requerimiento.py`: guarda de área inactiva y `area_organizacional_id` en el listado;
  - `services/proyecto_scope.py`: la ruta, en el conjunto de aislamiento empresarial;
  - `main.py`;
  - `scripts/install_clean.py`;
  - `tests/test_commercial_bootstrap.py`: ADMIN 121 y 18 concesiones iniciales.
- **Frontend:**
  - `api/areas.ts`, `pages/MaestrosAreasPage.tsx` y `.css`, `components/areas/AreasDialogos.tsx`;
  - `App.tsx`, `AppShell.tsx`, `KxShell.tsx` y `hooks/useModulosOrganizacion.ts`;
  - `MaestrosAreasRequerimientoPage.tsx` queda sin ruta y sin cambios, porque la lee un invariante V10.
- **Contrato:** `kardex_v10_1_successor_contract.py`, con los invariantes y 23 controles negativos de UAT-010, y `kardex_v10_1_successor_v1.json`, resellado.
- **Herramientas:** `.kardex-ai/tools/v10_uat010/`.

## 5. Pendiente y fuera de alcance

- **«Solo usuarios de esta área»:** fase 3, con aprobación propia. Usaría el alcance `area` que ya existe en el motor.
- **Roles personalizados asignables:** E2-B/C2B, fuera de UAT-010.
- **Vínculo trabajador ↔ usuario (M4):** no se implementó. Por eso los conteos de trabajadores y usuarios se muestran por separado: no se puede demostrar que sean personas únicas.
- **Bloqueo de la configuración al crear requerimientos:** el riesgo residual de la sección 2.
- **Permiso de lectura de la lista de trabajadores sin área:** exige gestionar. Quien solo ve, ve la cifra pero no abre la lista.

## 6. Suites pytest que requieren su propio entorno

Cuatro suites fallan en el entorno de esta instancia **exactamente igual con la base 329b3eb**:
- `test_authorization_architecture` (27 errores);
- `test_permission_resolver` (20 fallos);
- `test_multi_tenant_requisition` (12 fallos);
- `test_multi_tenant_warehouse` (41 fallos y 11 errores).

Tienen el mismo conjunto de pruebas fallidas y las mismas causas: la primera usa datos de la instalación principal; las de aislamiento necesitan dos clústeres (arnés MT-10) y un directorio temporal accesible.

Por eso **no son regresiones de UAT-010**. Su cobertura sobre las áreas la dan la aceptación API (aislamiento con una segunda organización), la migración con históricos (permisos efectivos de todos los usuarios) y el contrato. Las salidas completas están en `D:\KardexDevUAT010\run\pytest_*.txt`.

Las suites `test_organizacion_fase_a` y `test_clean_install` se omiten solas sin su entorno, también igual que en la base.
