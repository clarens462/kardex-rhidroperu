# Certificación técnica final — Kardex V10 (Gate oficial 1)

Fecha: 2026-11-07. Alcance autorizado: certificación técnica en entornos sintéticos y desechables.
Sin contacto con SUNAT, despacho real, migración persistente, activación de V10, push ni merge.

## 1. HEAD certificado

- Rama `work/v10-consolidacion`, worktree `D:/KardexIntegracionV10`, **HEAD `194efe7`**
  (`445151d` → `90a7bba` → `c5e181b` → `194efe7` sobre `b261c42`).
- Código de producto (backend, frontend, migraciones) idéntico a HEAD: los únicos cambios sin confirmar son
  herramientas de diagnóstico nuevas (`.kardex-ai/tools/v10_consolidacion/certificacion_*.py`), evidencia y documentación.
  `HANDOFF_LATEST.md` (cambio ajeno sin confirmar) se preservó; ver `HANDOFF_V10_DECISION_PROPIETARIO.md`.
- Cabeza Alembic final: `e8f9a0b1c2d3`. Frontend compilado desde HEAD (`npm run build`: texto, `tsc -b`, `vite build`) — PASS.

## 2. Indicadores

```
CLEAN_INSTALL_1      = PASS   (empresa A, PostgreSQL 18 vacío → E8)
CLEAN_INSTALL_2      = PASS   (empresa B, PostgreSQL 18 vacío → E8, esquema idéntico a A)
UPGRADE_MIGRATIONS   = PASS   (C6→E8 30/30; D7 con EPP histórico→E8 82/82)
BACKUP_RESTORE       = PASS   (94 tablas idénticas tras pg_dump/pg_restore; API opera sobre la restaurada; respaldo previo al upgrade restaurable)
BUSINESS_E2E         = PARTIAL (todos los circuitos PASS por API+BD reales; por interfaz C, D, E, F y recepción de B; ver §6)
STOCK_FIFO           = PASS
PURCHASES_PAYMENTS   = PASS
PARTIAL_RECEIPTS     = PASS
EPP_LIFECYCLE        = PASS
TENANT_ISOLATION     = PASS
AUTHORIZATION        = PASS
IDEMPOTENCY          = PASS
SUCCESSOR_CONTRACT   = PASS   (84 archivos, 86/86 controles negativos, candidato inactivo)

UNRESOLVED_P0 = 0
UNRESOLVED_P1 = 0

TECHNICAL_CERTIFICATION = PARTIAL

COMMERCIAL_READY = NO
V10_ACTIVE       = NO
REAL_DISPATCH    = DISABLED
SUNAT_REAL       = NOT_CONTACTED
```

Motivo único de PARTIAL: el encargo exige que los procesos se completen desde la interfaz. Los tramos
requerimiento → cotización → orden → pago (circuito B) y el registro de GRE externa (circuito G) se ejecutaron
en esta certificación solo por API real; no hubo FAIL, pero tampoco ejecución por interfaz (NOT_RUN, §6).
Todas las demás condiciones del gate se cumplen.

## 3. Matriz de módulos

| Módulo | Verificación sobre HEAD | Resultado |
|---|---|---|
| Instalación y configuración empresarial | Instalador normal, dos empresas desde vacío, sin datos ni rastros RHIDROPERU/DEMO, organizaciones/almacenes/áreas/usuarios/roles/módulos | PASS |
| Compras y pagos | Requerimiento→cotización→OC→aceptación→pago (API), recepción desde pago por UI con seis roles | PASS (UI parcial) |
| Recepción física parcial | 4+2 por UI, idempotencia, exceso, conflicto de clave, saldos financieros invariables | PASS |
| Inventario / FIFO / Kardex | Lotes, FIFO más antiguo primero, ajustes ±, anulaciones, Kardex con estados, conciliación stock=lotes | PASS (UI) |
| Inventario físico | Conteo ciego por UI, revisión, cierre con ajuste, cola aplicada al cierre, guardián 409 de corte | PASS (UI) |
| Reportes / trazabilidad | Reporte de inventario API+UI, documento/motivo/usuario/auditoría de anulaciones | PASS (UI) |
| EPP | Entrega, devolución parcial, custodia, inspección APTO/NO_APTO, autorización independiente, reincorporación a costo FIFO original, segunda entrega a otro trabajador por UI | PASS (UI) |
| GRE | Integrada sintética y externa simulada, salida única, cola, sin despacho real | PASS (API) |
| Seguridad | Autenticación, seis roles, módulos contratados, separación de empresas y proyectos | PASS |

## 4. Escenarios ejecutados sobre HEAD y resultados

Conjuntos independientes; **no se suman** como una suite única (hay solapamientos con las 481 y 100 históricas,
que no se reutilizaron como PASS de este gate).

| # | Escenario (ejecutor) | Entorno | PASS | FAIL | ERROR | Evidencia |
|---|---|---|---|---|---|---|
| 1 | Batería certificada dos instalaciones (`instalacion_limpia_v10` vía `certificacion_limpia_v10`) | A+B desde vacío | 402 | 0 | 0 | `BATERIA_402.json` |
| 2 | Versiones fiscales | estado tras batería | 6 | 0 | 0 | `FASE1_ESTADO_BATERIA.json` |
| 3 | Seis roles + recepción parcial UI | A tras batería / A y B nuevas | 35 / 35+32 | 0 | 0 | `FASE1B_INSTALACIONES_NUEVAS.json` |
| 4 | Integridad referencial, conciliación, aislamiento final | A+B tras operar | 2/2 | 0 | 0 | `FASE1_ESTADO_BATERIA.json` |
| 5 | Backup/restauración ampliado (todas las tablas) | A+B tras operar | 2/2 | 0 | 0 | idem |
| 6 | Circuitos C/E/F API+UI (`certificacion_circuitos_v10`) | A nueva | 35 | 0 | 0 | `CIRCUITOS_A.json` |
| 7 | Circuitos C/F sin módulo de inventario | B nueva | 13 | 0 | 0 | `CIRCUITOS_B.json` |
| 8 | Upgrade C6→E8 (`certificacion_upgrade_v10`) | C6 congelado `e2df19b` | 30 | 0 | 0 | `UPGRADE_C6_E8.json` |
| 9 | EPP D7→E8 + API + UI + aislamiento B (`epp_returns_suite_v10`) | D7 con EPP histórico | 82 | 0 | 0 | `EPP_D7_E8_SUITE.json` |
| 10 | EPP reincorporación/UI desde dos instalaciones vacías (`epp_final_focus_v10`) | A nueva ×2 | 48 | 0 | 0 | `EPP_FINAL_FOCUS.json` |
| 11 | EPP aprobación seis roles y bypass (`epp_approval_permissions_v10`) | A nueva | 13 | 0 | 0 | `EPP_APPROVAL_PERMISSIONS.json` |
| 12 | EPP FIFO entre proyectos (`epp_project_consumption_v10`) | A nueva | 4 | 0 | 0 | `EPP_PROJECT_SCOPE_AFTER.json` |
| 13 | Contrato sucesor candidato | estático | 86/86 | 0 | 0 | `SUCCESSOR.log` |
| 14 | Gate oficial V6 estático + controles negativos | principal | PASS | — | — | `GATE_V6_PRINCIPAL.log` |
| 15 | Gate V6 sobre la rama | rama | FAIL esperado | | | `GATE_V6_RAMA.log` (`OFFICIAL_SUCCESSOR_SOURCE_CHANGED`, previsto por el sucesor) |

Intentos fallidos conservados y clasificados (no renombrados como PASS):

- Recepción parcial B y circuitos B sobre el estado que deja la batería: la batería deja a propósito un inventario
  `EN_CONTEO` y operaciones en cola en B (E42/E43); las compras se encolan correctamente. Fixture no aplicable,
  igual que en el cierre anterior (`final_extra_suite`). Repetidos sobre instalaciones nuevas: PASS (nº 3 y 7).
- `epp_returns_suite` intentos 1–2 y `epp_final_focus` intento 1: el ejecutor seleccionaba trabajador en el panel
  saliente al cambiar de pestaña (carrera medida en `SONDA_SELECCION_*.json`). Repetidos con estabilización del
  ayudante CDP (`certificacion_cdp_estable_v10.py`: espera tras pulsar pestaña y tras seleccionar trabajador;
  sin cambiar aserciones ni producto): PASS. Ver P3-UI-003.
- Circuitos A: cinco intentos con defectos del diagnóstico propio (espera de nodos DOM sin `!!`, diálogo de
  confirmación no pulsado, mayúsculas, botones solo-DEV, expectativa de bloqueo de ajustes). Corregidos en la prueba;
  el producto no cambió. Directorios `reintento-circuitos_cef_a-intento-*`.

## 5. Migraciones comprobadas

- **Cadena completa desde vacío** hasta `e8f9a0b1c2d3` en dos clústeres; esquemas idénticos A/B (md5 de columnas,
  restricciones e índices); 0 FK no validadas.
- **C6 → E8** (antes de recepción parcial y de EPP): las 88 tablas existentes conservan su contenido exacto (SHA-256
  por tabla); seis tablas nuevas vacías; filas históricas de movimientos, lotes, consumos FIFO, movimientos
  financieros y documentos intactas tras operar; recepción parcial 2+2 idempotente con saldos financieros invariables;
  conciliación stock=lotes.
- **D7 con EPP histórico → E8**: ocho tablas históricas sin cambio; devolución/inspección/reincorporación sobre la base migrada.
- **Recuperación sin downgrade**: respaldo `pg_dump` previo al upgrade restaurado en otra base con huella idéntica.
- Ninguna migración sobre DEMO 5195, piloto, QA ni principal. Sin downgrade destructivo.

## 6. Procesos empresariales (§5 del encargo)

| Circuito | API + BD real | Interfaz |
|---|---|---|
| A. Empresa nueva | PASS (instalador oficial, dos empresas) | Instalación por CLI por diseño; administración por UI no recorrida en este gate |
| B. Requerimiento→…→pago→recepción parcial→stock | PASS | Recepción parcial y seis roles: PASS. Requerimiento, cotización, OC y pago: **NOT_RUN por UI** |
| C. Ingreso→movimientos→FIFO→ajustes→anulaciones→Kardex | PASS | PASS (ajuste con confirmación, anulación, Kardex 1440/375) |
| D. EPP entrega→devolución→custodia→inspección→autorización→reincorporación→otro trabajador | PASS | PASS |
| E. Inventario físico y conciliación | PASS | PASS (conteo ciego, revisión, cierre, cola aplicada) |
| F. Reportes y trazabilidad | PASS | PASS |
| G. GRE sintética/externa simulada | PASS (28+28 integrada, 56 externa) | **NOT_RUN por UI** |

## 7. Seguridad e integridad

Autenticación (sin sesión 401), autorización por rol (seis roles equivalentes en recepción y EPP; consulta y
proveedor sin compras ni stock ajeno), módulos contratados (B sin inventario físico: ajustes e inventario 403; HSE no
contratado 403), separación de organizaciones (tokens cruzados 401, cero rastros ajenos tras operar, una organización
por base), separación de proyectos (FIFO global sin exponer proyecto no asignado), idempotencia (recepciones, EPP,
doble envío UI), concurrencia (misma clave una vez; claves distintas con tope de cantidad), duplicados (compra con
documento repetido 409; anulación repetida rechazada; GRE salida única), sobredevolución EPP rechazada, inspección y
autorización independientes, historial íntegro (anulaciones conservan movimientos), consistencia pagos/compras/almacén
(saldos sin cambio al recibir), restricciones de activación real (sucesor inactivo, gate V6 vigente, sin despacho real).

## 8. Backups

`pg_dump -Fc` + `pg_restore --exit-on-error` en A y B tras toda la operación: huella SHA-256 idéntica en las 94 tablas,
misma revisión Alembic, triggers iguales, 0 FK no validadas, API arranca sobre la base restaurada con el mismo stock
total. Suites `backup_a/b` de la batería: 6+6 PASS. Respaldo previo al upgrade C6 restaurable con contenido exacto.

## 9. Defectos restantes

- P0: 0. P1: 0. P2: 0.
- **P3-UI-001** Inventario físico: "Ajuste de inventario" está habilitado antes de que llegue el almacén operativo; un
  clic temprano envía `almacen_codigo=""` y se muestra "Request failed with status code 422". Sin efecto en datos
  (rechazo del servidor). Mejora: deshabilitar hasta cargar y traducir el error.
- **P3-INV-002** Ajustes manuales y anulaciones no se encolan ni se bloquean con un inventario abierto (compras,
  entregas y devoluciones sí). Integridad protegida: el cierre rechaza con 409 si el stock difiere del corte; el
  operador debe revertir o cancelar. Mejora de UX: advertir o bloquear antes.
- **P3-UI-003** EPP: en el ejecutor histórico, seleccionar trabajador inmediatamente después de cambiar de pestaña
  pudo perder la selección (2 de 2 en `epp_returns_suite` sin estabilizar). No reproducido con instrumentación ni en
  sondas a 1440/375; sin escritura posible sin revisión y confirmación explícitas. Causa raíz no cerrada.
- Retirado: la nota previa sobre "Generar datos de prueba" no aplica; ese botón y "Rellenar con stock actual" solo
  existen con `import.meta.env.DEV`, no en el build de producción.
- Barrido histórico de pytest (120 PASS/11 FAIL/3 ERROR/70 SKIP, `HISTORICAL_FAILURES.md`): **NOT_RUN** en este gate;
  depende de QA protegida y diagnósticos con privilegios; su clasificación previa sigue vigente y no se reinterpreta.

## 10. Riesgos y limitaciones

- UI end-to-end de compras previas a la recepción y de GRE externa no ejecutadas (motivo de PARTIAL).
- Gate oficial V6 en modo pleno reservado al operador autorizado (NOT_RUN). Validación tributaria real y migración
  persistente son gates separados.
- La instancia 5210 conserva una versión anterior y no se actualizó; las pruebas de UI usaron instancias temporales
  `http://127.0.0.1:5291`, `:5293` y `:5294` (vite preview de `frontend/dist` compilado desde `194efe7`, API
  8041/8042 sobre clústeres desechables 55481/55482), ya detenidas.
- Ayudantes de prueba con tiempos ajustados para la UI EPP (documentado); el producto no cambió.

## 11. Reproducción

Desde `D:/KardexIntegracionV10`, con `CERT_V10_OUT=D:/KardexCertificacionV10` y el Python del principal
(`D:/proyectos/kardex-rhidroperu/backend/.venv/Scripts/python.exe`); PostgreSQL 18; puertos libres 55481/55482,
8041/8042, 5291/5293/5294:

```
python .kardex-ai/tools/v10_consolidacion/certificacion_redirigir_v10.py .kardex-ai/tools/v10_consolidacion/certificacion_limpia_v10.py
python .kardex-ai/tools/v10_consolidacion/certificacion_redirigir_v10.py .kardex-ai/tools/v10_consolidacion/certificacion_reintento_v10.py
python .kardex-ai/tools/v10_consolidacion/certificacion_redirigir_v10.py .kardex-ai/tools/v10_consolidacion/certificacion_upgrade_v10.py
python .kardex-ai/tools/v10_consolidacion/certificacion_cdp_estable_v10.py .kardex-ai/tools/v10_consolidacion/epp_returns_suite_v10.py
python .kardex-ai/tools/v10_consolidacion/certificacion_cdp_estable_v10.py .kardex-ai/tools/v10_consolidacion/epp_final_focus_v10.py
python .kardex-ai/tools/v10_consolidacion/certificacion_redirigir_v10.py .kardex-ai/tools/v10_consolidacion/epp_approval_permissions_v10.py
python .kardex-ai/tools/v10_consolidacion/certificacion_redirigir_v10.py .kardex-ai/tools/v10_consolidacion/epp_project_consumption_v10.py before   (luego after)
python .kardex-ai/tools/kardex_v10_1_successor_contract.py verificar --negative-controls
```

`certificacion_redirigir_v10.py` ejecuta los ejecutores históricos sin modificarlos y redirige su evidencia, de modo
que `D:/KardexEppReturnsV10`, `D:/KardexCierreFuncionalV10` y `D:/KardexV10Local/evidencia/limpio` quedan intactos.
Cada clúster tiene recibo con identidad, puerto y propósito; parada verificada y eliminación en `finally`.
Evidencia completa: `D:/KardexCertificacionV10` (≈6 MB). Copia compacta con manifiesto SHA-256:
`.kardex-ai/evidence/v10_certificacion/`. Índice Graphify del worktree actualizado (sin nodos obsoletos).

## 12. Recomendación técnica

El backend, las migraciones, los backups, la seguridad y los circuitos de inventario, FIFO, recepción parcial y EPP
están técnicamente listos, con evidencia sobre el código final y sin P0/P1. Antes de pasar al **gate tributario**,
completar solo la verificación por interfaz de requerimiento → cotización → OC → pago y de GRE externa (dentro del
alcance ya autorizado, sintético y desechable). Con eso, el dictamen pasaría a PASS. Después, piloto controlado.
Los P3 pueden programarse sin bloquear el gate.
