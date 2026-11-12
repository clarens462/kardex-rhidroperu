# UAT-010B: Estabilización de Áreas y Requerimientos

Estado: **CANDIDATO en rama aislada** `feat/uat-010b-areas-requerimientos`, worktree `D:/KardexFixUAT010B`.
- Base: `5bd889d`, HEAD certificado de UAT-010, verificado limpio antes de empezar.
- Commits locales, sin push ni merge. No integrado en el Kardex personal ni en OWNER_UAT 5230, que no se tocaron.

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
| Aceptación API, `aceptacion_uat010b.py` | **69/69**: ver el desglose debajo |
| Instalación limpia, `instalacion_limpia_uat010b.py` | **PENDIENTE: no se ejecutó.** Script listo |
| E2E en navegador, `e2e_uat010b.cjs` | **INCOMPLETA.** Claude Code detuvo la ejecución por falta de memoria del equipo. Ver el detalle debajo |
| Regresión de UAT-010 (API de 90 casos y E2E de 53 casos) | **PENDIENTE: no se ejecutó.** `regresion_uat010.py` está listo y corre la suite de UAT-010 sin cambios, salvo la cabeza esperada |
| `pytest` del backend | **PENDIENTE: no se ejecutó.** `tsc` y `py_compile` dan OK |
| Contrato sucesor | **PASS**: 164 archivos y 189/189 controles. Ver la sección 4 |
| Gate V6 | FAIL `OFFICIAL_SUCCESSOR_SOURCE_CHANGED: gre5e/outbox_pg.py`, **idéntico en 5bd889d**. Es el mismo estado documentado en UAT-010; UAT-010B no lo cambia |

**Detalle del E2E incompleto:**
- **Lo que se alcanzó a ver:** capturas en `D:/KardexDevUAT010B/resultados/e2e_uat010b/capturas`.
  - **Escritorio:**
    - radio habilitado y apagado;
    - diálogo con motivo obligatorio;
    - área restringida;
    - diálogo de excepción;
    - excepción listada con «Revocar».
  - **Solo lectura.**
  - **1024 px.**
  - **Móvil:** pestaña, diálogo de excepción y diálogo para abrir el área.
- **Dos casos fallaron por un error del guion, no del producto.** `contabilidad.uat` no tiene Compras en la interfaz y fue redirigida al inicio al abrir «Nuevo requerimiento».
  - El guion ya usa `jefe.uat` (rol ALMACEN, área Operaciones) y `correr_e2e.py` le pasa `PW_JEFE`.
  - Hay que volver a ejecutarlo.
- **Limpieza tras la interrupción:**
  - se detuvieron los procesos huérfanos de Node y Chromium y se borró su perfil temporal;
  - la excepción que quedó activa se revocó por la API, con auditoría.
  - La instancia quedó con 0 políticas encendidas y 0 excepciones activas.

**Cómo completar:** `restaurar_sembrada.py`, luego `correr_e2e.py e2e_uat010b.cjs <salida> CHROMIUM_EXE=<ms-playwright>/chromium-1248/chrome-win64/chrome.exe`; después `instalacion_limpia_uat010b.py` y `regresion_uat010.py`.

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

`kardex_v10_1_successor_contract.py` sigue `CANDIDATO`, inactivo y sin gate. **Resellado: 164 archivos, invariantes V10 PASS y controles propios 189/189** (174 anteriores y 15 nuevos).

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

Se agregan 15 controles negativos.

## 5. Reversión

Ver la sección «Plan de reversión» de `.kardex-ai/tools/v10_uat010b/README.md`.

## 6. Fuera de alcance y riesgos residuales

- **Asociación almacén–área:** `areas_requerimiento.asociar` puede desactivar una asociación en paralelo a una creación sin bloquear la fila de la asociación.
  - El efecto es el mismo que el riesgo anterior, pero acotado a un almacén.
  - No se pidió y se deja documentado.
- **Catálogo de productos:** `listar_productos_catalogo_requerimiento` sigue mostrando los productos de un área restringida a quien no pertenece. Es solo lectura y la creación lo rechaza.
- **Solicitante HSE en almacenes generales:** su visibilidad histórica (solo almacenes HSE) hace que el alta en un almacén general devuelva 404 y se revierta.
  - Es comportamiento previo, ajeno a UAT-010B.
  - Por eso las pruebas usan `contabilidad.uat` como solicitante de otra área.
