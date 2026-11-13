# UAT-010B: Estabilización de Áreas y Requerimientos

Estado: **CERTIFICACIÓN PARCIAL en rama aislada** (ver la sección 3: `pytest` multiempresa sin entorno) `feat/uat-010b-areas-requerimientos`, worktree `D:/KardexFixUAT010B`.
- Base: `5bd889d`, HEAD certificado de UAT-010, verificado limpio antes de empezar.
- Commits locales, sin push ni merge. No integrado en el Kardex personal ni en OWNER_UAT 5230, que no se tocaron.
- **Aceptación funcional del propietario: PASS 7/7** (2026-11-13), con la corrección visual UAT-010B-UI-01 aprobada. Ver la sección 8. La regresión global del backend sigue sin certificar.

Instancia de revisión: `DEV_UAT010B_REQUERIMIENTOS`, http://127.0.0.1:5311/maestros/areas (API 8131, PG 55711), datos 100 % ficticios.
- Se creó restaurando `sembrada_uat010.dump`, la base aprobada en UAT-010; después se aplicó la migración de UAT-010B.
- De `DEV_UAT010` (5301) solo se leyó ese respaldo y se copiaron las claves DPAPI de las cuentas ficticias: sigue igual y encendida.

## 1. Decisiones del propietario (tomadas al inicio de UAT-010B)

| Tema | Decisión |
|---|---|
| Cómo se configura la política | **Por área**: el interruptor «Solo usuarios de esta área» que UAT-010 dejó diseñado y deshabilitado. Apagado por defecto |
| Excepciones | Las otorga un **ADMIN con `areas.gestionar` y `almacenes.editar`** desde Áreas, como concesión personal del permiso nuevo `requerimientos.crear_otras_areas`, en un servicio separado del de áreas |

## 2. Qué se corrigió y qué se agregó

### Carrera «crear requerimiento / desactivar área» (riesgo residual de UAT-010, sección 2)

- **Antes (5bd889d):** `crear_requerimiento` leía la configuración sin bloqueo. Si una desactivación estaba en curso, la creación solo esperaba la clave foránea y luego insertaba igual: quedaba un requerimiento pendiente en una configuración cerrada.
- **Ahora:** antes de insertar, `alcance_requerimientos.bloquear_y_exigir` relee con `FOR SHARE`, en este orden, la pertenencia del solicitante y la fila de la configuración, y vuelve a comprobar `habilitada`.
  - Si la desactivación confirma primero, la creación lo ve y responde 422 sin escribir.
  - Si la creación va primero, la desactivación espera y cuenta ese pendiente: 409.
- **Orden de bloqueos sin ciclos.** Ninguna combinación produce interbloqueos:

| Operación | Orden |
|---|---|
| Crear | usuario → configuración |
| Desactivar | área → configuración |
| Cambiar de área | usuario → área |
| Política | área → configuración |
| Excepciones | usuario objetivo → área |

### Política «Solo usuarios de esta área»

- **Esquema:** `areas_requerimiento.solo_usuarios_area`, booleano `NOT NULL DEFAULT false`, en la migración aditiva `d1e2f3a4b5c6`.
  - Encenderla exige el vínculo con un área (`CHECK ck_areas_req_solo_area_vinculada`).
  - Sin tablas nuevas.
- **Apagada,** comportamiento histórico: cualquier usuario con `requerimientos.crear` pide a nombre de cualquier área habilitada.
- **Encendida,** el servidor solo admite al solicitante si cumple una de estas condiciones:
  - pertenece al área (`usuarios.area_organizacional_id`);
  - tiene la excepción con alcance de esa área o de toda la organización.
  - En cualquier otro caso responde 403.
- **Lo que sigue exigiéndose igual:** `requerimientos.crear`, el catálogo restringido por almacén y la configuración habilitada.
- **El rol ADMIN no queda exento.**
- **Cambiarla:**
  - exige ADMIN, `areas.gestionar` y `almacenes.editar`, y un motivo de al menos 5 caracteres;
  - queda en auditoría como `POLITICA_ALCANCE_REQUERIMIENTOS`, con el antes, el después y el motivo;
  - se puede apagar aunque el área esté inactiva, para volver siempre al comportamiento histórico.
- **Requerimientos ya registrados:** no cambian y siguen su trámite (enviar, cotizar, aprobar, etc.). La política gobierna solo las altas.

### Excepciones

- **Qué son:** el permiso `requerimientos.crear_otras_areas`, con alcances `area` y `tenant`, en el catálogo existente (142 permisos).
- **Cómo se guardan:** como concesión personal `RESTRICTED` en `asignaciones_permiso` y `alcances_permiso`. Las evalúa el motor actual, `evaluar_permiso`.
- **Nunca:** a un rol, de forma `GLOBAL`, a la propia cuenta ni a una cuenta de proveedor.
- **La migración no la concede a nadie:** los permisos efectivos de todos los usuarios son idénticos antes y después.
- **Otorgar y revocar exigen un motivo,** que queda en auditoría como `OTORGAR_` o `REVOCAR_EXCEPCION_REQUERIMIENTOS`.
  - Revocar quita el alcance; sin alcances, la concesión queda inactiva y no se borra.
  - Volver a otorgar reutiliza la misma fila.
  - Los reintentos son idempotentes.
- **Las escribe solo `services/alcance_requerimientos.py`.** El servicio de áreas sigue sin escribir concesiones (invariante `AREA_OTORGA_PERMISOS`) y pertenecer a un área sigue sin otorgar permisos.

### Interfaz (sin cambios visuales generales)

- **Áreas → pestaña Requerimientos:**
  - el grupo «¿Quién puede pedir…?» ya no está deshabilitado: cada cambio pide confirmación y motivo;
  - nueva sección **Excepciones**, con «Agregar excepción» (persona y alcance) y «Revocar».
- **Nuevo requerimiento:** solo ofrece las áreas en las que la sesión puede pedir (campo `puede_pedir` del servidor, que vuelve a decidir al crear).
- **Permisos efectivos:** el texto sobre requerimientos ya no dice «como hoy».

## 3. Pruebas

| Suite | Resultado |
|---|---|
| Migración sobre históricos, `migracion_historica_uat010b.py` | **15/15**. Copia de la base aprobada de UAT-010 en `c0d1e2f3a4b5`.<br>Ninguna fila cambia, ni siquiera la auditoría. Política apagada en todas y catálogo de 142 permisos. **Permisos efectivos de todos los usuarios idénticos** con el motor real.<br>La base rechaza la política sin área. La reversión **se detiene** con la política encendida o una excepción activa; con todo apagado vuelve exacta, y el nuevo `upgrade` también |
| Carrera antes y después, `carrera_antes_despues_uat010b.py` | **Se reproduce en 5bd889d:** 201 y un pendiente en la configuración cerrada. **Corregida en la rama:** espera, 422 y 0 pendientes. La API de la base se lanzó en 8132 solo durante la prueba y se detuvo.<br>Nota: en 5bd889d la creación también espera, pero solo por el bloqueo de la clave foránea, y después inserta igual. El criterio `reproduce_en_5bd889d` se corrigió tras la ejecución; los valores medidos no cambiaron |
| Aceptación API, `aceptacion_uat010b.py` | **69/69** con el código final. Ver el desglose debajo |
| E2E en navegador, `e2e_uat010b.cjs` | **31/31**, con 10 auditorías de calidad y 3 de scroll a 1440, 1024 y 390 px.<br>Intento 1 incompleto: Claude Code lo detuvo por falta de memoria y dos casos usaban un usuario sin Compras en la interfaz. Se conserva en `resultados/e2e_uat010b_intento1` |
| Instalación limpia, `instalacion_limpia_uat010b.py` | **11/11**. Concesiones de rol y personales **idénticas** a una instalación con 5bd889d (mismo instalador y clúster); el catálogo solo suma el permiso nuevo, sin asignar.<br>Intento 1: 8/9, porque el ejecutor esperaba 18 concesiones de otro fixture. Se conserva como `*_intento1` |
| Riesgos adicionales, `riesgos_uat010b.py` | **16/16**. Ver la sección 6.<br>Intento 1: 15/16, porque el ejecutor exigía 200 en existencias a una concesión limitada a un almacén HSE; no había exposición |
| Regresión de UAT-010, API, `regresion_uat010.py` | **90/90**. Suite de UAT-010 sin cambios, salvo la cabeza esperada |
| Regresión de UAT-010, navegador, `regresion_e2e_uat010.py` | **53/53**.<br>Intento 1: 48/49 (4 sin ejecutar) por `FLUJO3_SOLO_AREA_DESHABILITADA`, la aserción de la corrección B que UAT-010B cambia por decisión del propietario. Única sustitución documentada en el ejecutor |
| `pytest`, `pytest_uat010b.py` (rama y `--base` 5bd889d) | **PARCIAL**.<br>`test_commercial_bootstrap` y `test_permission_route_batch_v1` (21/21) pasan; `organizacion_fase_a` y `clean_install` se omiten solos sin su entorno.<br>4 suites fallan por entorno, **idénticas por identificador en 5bd889d** (111 pruebas). Ver el detalle debajo |
| `tsc` y `py_compile` | OK |
| Contrato sucesor | **PASS**: 164 archivos y 191/191 controles.<br>Validación final sobre `b6fda83` el 2026-11-13: código 0, ver la sección 4 |
| Gate V6 | FAIL `OFFICIAL_SUCCESSOR_SOURCE_CHANGED: gre5e/outbox_pg.py`, **idéntico en 5bd889d** y preexistente |

**Suites `pytest` que fallan por entorno (sin ejecutar de forma útil aquí):**

| Suite | Causa |
|---|---|
| `test_authorization_architecture` | `NoResultFound`: espera datos de la instalación principal |
| `test_permission_resolver` | Espera usuarios de la instalación principal |
| `test_multi_tenant_requisition` y `test_multi_tenant_warehouse` | El intento 2 corrigió `WinError 5` con `--basetemp`. Siguen en `TEST_EGRESS_DENIED: unregistered_local_destination`: necesitan el arnés MT-10 de dos clústeres, que no se creó porque está prohibido levantar clústeres simultáneos.<br>El aislamiento entre organizaciones lo cubren la aceptación API (UAT-010 y UAT-010B) y los riesgos |

**Desglose de la aceptación API (69/69):**
- **Comportamiento histórico por defecto.**
- **Autoridad:**
  - sin sesión: 401;
  - ADMIN sin `almacenes.editar`, otros roles y proveedor: 403;
  - motivo y campos estrictos: 422;
  - área sin configuración, técnica o inactiva: 409.
- **Aplicación en el servidor:** solicitante de otra área 403, también al reintentar; miembro 201; ADMIN no exento.
- **Operaciones pendientes:** un borrador anterior se envía y los pendientes siguen bloqueando la desactivación.
- **El área no otorga permisos:** mover a una persona a otra área no cambia sus permisos efectivos.
- **Excepciones:** de área y de empresa, una excepción de área no se extiende a otras, no salta la lista de productos, revocar, volver a otorgar y reintentos.
- **Aislamiento** con una segunda organización ficticia.
- **5 pruebas de bloqueo deterministas.** La creación espera y decide con el resultado confirmado de:
  - la desactivación;
  - la política;
  - la revocación;
  - el cambio de área.
  - Y, al revés, la desactivación espera a una creación en curso.
- **8 rondas de carrera real** entre 5 altas y 1 desactivación: siempre 0 pendientes huérfanos, y se vieron los dos desenlaces.
- **Concurrencia:** otorgamientos y políticas simultáneos con una sola escritura; mezcla concurrente de 10 operaciones × 6 sin errores 500.
- **Auditoría con motivo,** permisos efectivos finales idénticos a los iniciales y red solo local.

## 4. Contrato sucesor

`kardex_v10_1_successor_contract.py` sigue `CANDIDATO`, inactivo y sin gate. **Resellado: 164 archivos, invariantes V10 PASS y controles propios 191/191** (174 anteriores y 17 nuevos).

**Antes de sellar se corrigió el fin de línea del worktree nuevo.** Con `core.autocrlf=true`, `git worktree add` había dejado en CRLF 788 archivos que el índice guarda en LF, y el contrato los marcaba como alterados.
- Se normalizaron y los 22 archivos fijados como `eol=crlf` en `.gitattributes` se dejaron en CRLF.
- Los 1313 archivos que la rama no cambia son idénticos byte a byte a los del worktree certificado `D:/KardexFixUAT010`.
- Los dos archivos nuevos del backend se fijan como `-text` en `.gitattributes`, igual que hizo UAT-010.

**Cambios deliberados en invariantes de UAT-010,** por la decisión del propietario:

| Invariante | Antes | Ahora |
|---|---|---|
| `UI_AREAS_FUERA_DE_LO_APROBADO` | Exigía el radio deshabilitado | Exige el radio ligado a la política del servidor |
| `AREAS_ORGANIZACION_DESDE_LA_PETICION` | 7 modelos estrictos | 9 modelos estrictos |

**Invariantes nuevos de UAT-010B:**
- `CREACION_SIN_BLOQUEO`
- `ALCANCE_NO_APLICADO`
- `EXCEPCION_SIN_AUTORIDAD`
- `EXCEPCION_AMPLIA`
- `MIGRACION_UAT010B_CONCEDE_O_SIN_GUARDAS`
- `UAT010B_INSTALACION_O_UI`
- `ASOCIACION_LEIDA_SIN_BLOQUEO` (riesgo A)
- `SELECCION_SIN_ALCANCE` (riesgo B)

Se agregan 17 controles negativos.

**Validación final (2026-11-13, HEAD `b6fda83`).** El checkpoint del 2026-11-12 registraba el inicio del paso `6_contrato` sin resultado; se cerró con una sola ejecución de `validar --negative-controls`.
- Código de salida 0, sin salida de error.
- 164 archivos, invariantes V10 PASS, controles propios **191/191**, ninguna mutación sin detectar.
- `CANDIDATO`, `activo: false`, `gate_activo: false`: sin activación ni promoción.
- Es estática: solo lee archivos y usa `git` de lectura. No se escribió ningún archivo del worktree.
- Evidencia: `D:/KardexDevUAT010B/resultados/CONTRATO_SUCESOR_UAT010B_FINAL.json`, con una línea nueva en `CHECKPOINT_UAT010B.jsonl`. Las líneas anteriores se conservan.

**Resellado por UAT-010B-UI-01 (2026-11-13).** La corrección visual cambia 2 de los 164 archivos sellados.

| Archivo | sha256 anterior | sha256 nuevo |
|---|---|---|
| `frontend/src/components/areas/AreasDialogos.tsx` | `e1388072…218d93ea` | `1703831b…74be8481` |
| `frontend/src/pages/MaestrosAreasPage.css` | `62961bd7…c803dbb3` | `f1303bdc…acffff2` |

- **Antes de sellar,** ensayo en memoria con los hashes nuevos: ningún cambio sin declarar, invariantes V10 y propias PASS, controles negativos **191/191**. Ninguna invariante depende de este diálogo.
- **Sellado** con `sellar`: 164 archivos, solo esos 2 hashes cambian en `kardex_v10_1_successor_v1.json`.
- **Validación posterior** (`validar --negative-controls`): código 0, invariantes V10 PASS, controles propios **191/191**, `CANDIDATO`, `activo: false`, `gate_activo: false`.

## 5. Reversión

Ver la sección «Plan de reversión» de `.kardex-ai/tools/v10_uat010b/README.md`.

## 6. Riesgos adicionales: comprobados y resueltos

### A. Carrera «desactivar la asociación almacén–área / crear requerimiento»: DEFECTO REAL, CORREGIDO

**Causa:**
- `crear_requerimiento` leía `areas_requerimiento_almacenes.activo` en `_obtener_area_almacen` **antes** de tomar el bloqueo de la configuración.
- `areas_requerimiento.asociar`, el único escritor de la asociación, bloquea la configuración con `FOR UPDATE`.
- Así, la creación esperaba al cambio y seguía con el valor viejo: un requerimiento entraba por una asociación ya cerrada.
- El catálogo abierto o restringido y la lista de productos ya se leían después del bloqueo y no estaban afectados.

**Corrección mínima:** `bloquear_y_exigir` recibe el almacén y relee la asociación **después** del bloqueo. Si está inactiva, responde 422.

**Pruebas (`riesgos_uat010b.py`):**
- **Determinista:**
  - con 5bd889d: 201 y 1 requerimiento en la asociación cerrada;
  - con la rama: espera, 422 y 0.
- **8 rondas reales** de 5 altas y 1 desactivación: siempre «todo o nada» (5 aceptadas o 0) y filas iguales a altas aceptadas. Toda alta posterior al cierre recibe 422 y no hay errores 500.

**Variante «desactivar el almacén»:** no es alcanzable. `almacen.referencias` impide inactivar un almacén con cualquier fila en `areas_requerimiento_almacenes` (409, «áreas asignadas»), y un requerimiento siempre la necesita. Comprobado (`almacen_asociado_no_se_desactiva`).

**Contrato:** invariante `ASOCIACION_LEIDA_SIN_BLOQUEO` y control negativo `asociacion_sin_releer`.

### B. Autorización del catálogo: política documentada y comprobada

| Capacidad | Permiso o regla | Comportamiento comprobado |
|---|---|---|
| Consultar el catálogo general de productos | `catalogos.productos.ver` (sin cambios) | Mismas respuestas con o sin la política de áreas; **no se bloquea** |
| Seleccionar productos para un requerimiento (`/api/requerimientos/catalogos/productos?area_codigo=…`) | Mismo criterio que crear | **Área abierta:** igual que antes.<br>**Área restringida:** miembro o excepción, 200; ajeno, 403, también ADMIN.<br>**Antes de la corrección:** un ajeno veía la lista restringida del área. Corrección mínima: `alcance_requerimientos.exigir_seleccion` |
| Consultar existencias (`/api/stock`, `/api/stock/almacenes`) | `stock.ver` (sin cambios) | Solo reciben datos quienes tienen `stock.ver`; sin él, 403.<br>Una concesión limitada a un almacén HSE no abre el listado general: restricción previa más estricta, no una exposición |
| Costos | Fuera del catálogo de selección | La respuesta de selección solo trae `id`, `codigo`, `descripcion`, `marca` y `unidad`: **sin existencias ni costos** |

Encender la política y otorgar una excepción no cambian los permisos efectivos de nadie (motor real, `politica_y_excepcion_no_cambian_permisos`). Una excepción no da existencias.

**Contrato:** invariante `SELECCION_SIN_ALCANCE` y control negativo `seleccion_sin_alcance`.

## 7. Riesgos residuales

- **Solicitante HSE en almacenes generales:** su visibilidad histórica hace que el alta en ALM-GEN devuelva 404 y se revierta.
  - Es comportamiento previo, ajeno a UAT-010B.
  - Las pruebas usan otro solicitante.
- **Sin ejecutar aquí:** las suites `pytest` que necesitan el arnés MT-10 o los datos de la instalación principal. Ver la sección 3.
- **OWNER_UAT 5230 apagada tras una salida inesperada de PostgreSQL** (`unexpected postmaster exit`, 2026-11-10 00:05).
  - No se reparó ni se reinició.
  - Antes de volver a usarla requiere una comprobación independiente de PostgreSQL y de su respaldo.
- **Índice de Git del worktree:** `git status` marca 765 archivos (`.M`), pero `git diff` no encuentra diferencias de contenido y los objetos de HEAD e índice coinciden.
  - No se normalizó ni se reinició nada.
- **UI-02: corregido después del cierre en la rama `fix/pre-integracion-ui02`** (ver `.kardex-ai/PRE_INTEGRACION_UI02.md`). Hallazgo original, que se conserva:
- **Hallazgo UAT-010B-UI-02, sin corregir: «Elegir productos» (`DlgProductos`)** tiene el mismo mecanismo que UI-01. Su lista `.ar-productos` lleva `overflow:auto` dentro del cuerpo flex del diálogo y cede la altura que falta.
  - **Evidencia:** catálogo mostrado como «Solo una lista» solo en el navegador de la sonda, sin escrituras.
    - Lista de 320 px con 18 productos a 1440×900, 1366×640, 1280×720, 1024×768 y 390×844.
    - 311 px a 1024×600.
    - **101 px (unas 3 filas) a 844×390**, móvil horizontal.
  - **Alcance:** solo alturas de ventana bajas. Sigue usable con su propio desplazamiento; no oculta datos ni afecta permisos.
  - **Corrección propuesta, no aplicada:** `flex-shrink:0` y `max-height:min(320px,45dvh)` en la lista de `DlgProductos`, con la misma sonda en esos 7 tamaños.
  - **Evidencia en disco:** `D:/KardexDevUAT010B/resultados/ui01_selector_excepciones/productos_hallazgo/`.

## 8. Aceptación del propietario y corrección UAT-010B-UI-01

### Aceptación funcional (2026-11-13)

**Recorrido** en DEV_UAT010B (http://127.0.0.1:5311), encendida con su `control_dev.py` sin reinstalar, migrar ni restaurar.
- Al arrancar, PostgreSQL hizo su recuperación automática tras un apagado no limpio el 12-11: rehízo un registro WAL, sin errores.

**Resultados observados y comunicados por el propietario** durante la revisión. No se repitieron operaciones sobre los datos de prueba.

| Indicador | Resultado |
|---|---|
| `OWNER_FUNCTIONAL_ACCEPTANCE` | PASS |
| `MANUAL_TESTS` | 7/7 |
| `EXCEPTION_REVOKED` | YES |
| `RESTRICTION_POLICY_RESTORED` | YES |
| `HISTORICAL_REQUIREMENT_PRESERVED` | YES |

- **Coherencia con la base, solo lectura:**
  - LOGISTICA vuelve a «Cualquier usuario con permiso» con 0 excepciones;
  - la auditoría registra la política (10:25) y la excepción de jefe.uat (16:34), ambas de admin.uat con motivo.
- **Sin cambio:** `GLOBAL_BACKEND_REGRESSION` sigue sin certificar. Ver las secciones 3 y 7.

### UAT-010B-UI-01: selector de usuarios en «Agregar excepción»

**Defecto:** al buscar `je`, el resultado quedaba recortado en una franja con barra de desplazamiento.

**Causa:**
- La lista reutilizaba `.ar-productos` (`overflow:auto`, `max-height:320px`) dentro de `.ar-dlg .cu`, un cuerpo flex en columna limitado por `max-height:calc(100dvh - 32px)`.
- Con `overflow` distinto de `visible`, su altura mínima automática es 0, así que cedía todo el espacio que faltaba.
- Además, `.ar-productos label` anulaba el relleno de las tarjetas `.ar-radio`.

**Corrección**, solo en este selector y sin cambios de backend, permisos ni datos:
- `AreasDialogos.tsx`, en `DlgExcepcion`:
  - la lista usa la clase propia `ar-candidatos`;
  - el estado vacío se anuncia con `role="status"`;
  - si la búsqueda oculta a la persona elegida, se indica cuál está seleccionada.
- `MaestrosAreasPage.css`:
  - `.ar-candidatos` con `flex-shrink:0` y `max-height:min(320px,45dvh)`: si el diálogo no cabe, se desplaza su cuerpo;
  - tarjetas sin el relleno anulado;
  - foco visible al navegar con teclado.
- `.ar-productos` y `CompraCombobox` no cambian.

**Pruebas,** sobre el frontend compilado del código final: fuentes 16:43, compilación 16:44, sondas después. Ambas sondas solo leen y cierran con Cancelar o Escape.

| Prueba | Resultado |
|---|---|
| `tsc` y codificación de textos | OK |
| `sonda_excepcion.cjs` a 1440, 1280, 1024 y 390 px | ANTES 30/32; DESPUÉS **32/32**.<br>Lista completa (a 390: de 18/72 px a 84/84), búsqueda por nombre y por usuario, «Otorgar excepción» solo con persona y motivo, estado vacío, sin errores JS |
| `regresion_ui01.cjs` a 1440, 1024 y 390 px | **21/21**.<br>Teclado, foco visible, selección oculta indicada, calidad y scroll con los auditores existentes, Escape devuelve el foco, estilos de `.ar-productos` sin cambios |

- **E2E de UAT-010B (31 casos) no repetido:** restaura un respaldo y otorga excepciones, y habría borrado los datos de la aceptación manual.
- **Evidencia y capturas ANTES/DESPUÉS:** `D:/KardexDevUAT010B/resultados/ui01_selector_excepciones/`.
- **Scripts:** en `.kardex-ai/tools/v10_uat010b/`.
- **Frontend:** el compilado certificado anterior se conserva en `D:/KardexDevUAT010B/frontend-dist-b6fda83`.
