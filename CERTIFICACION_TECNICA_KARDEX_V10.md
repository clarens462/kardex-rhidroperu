# Certificación técnica final — Kardex V10 (Gate oficial 1)

Fecha: 2026-11-07. Alcance autorizado: certificación técnica en entornos sintéticos y desechables.
Sin contacto con SUNAT, despacho real, migración persistente, activación de V10, push ni merge.

## 1. HEAD certificado y commits

- Rama `work/v10-consolidacion`, worktree `D:/KardexIntegracionV10`.
- **Código de aplicación certificado: `1005bda`** (`194efe7` + corrección P1-GRE-UI-001).
  La única diferencia de producto entre `194efe7` y `1005bda` es `frontend/src/pages/GreExternasPage.tsx` (2 líneas).
  Backend, migraciones, instalador y demás frontend son idénticos, por lo que la batería y las suites ejecutadas sobre
  `194efe7` siguen siendo aplicables. Los dos recorridos de interfaz finales se ejecutaron sobre `1005bda`.
- Commits de este gate: `f18ad59` (evidencia parcial y herramientas), `1005bda` (corrección P1 + contrato sucesor
  resellado), y el commit documental final que contiene este dictamen.
- Cabeza Alembic final: `e8f9a0b1c2d3`. Frontend compilado desde HEAD (`npm run build`: texto, `tsc -b`, `vite build`) — PASS
  en `194efe7` y de nuevo tras la corrección.
- `HANDOFF_LATEST.md` (cambio ajeno sin confirmar) se preservó; ver `HANDOFF_V10_DECISION_PROPIETARIO.md`.

## 2. Indicadores

```
PURCHASES_UI_E2E        = PASS   (33/33 sobre 1005bda)
EXTERNAL_GRE_UI_E2E     = PASS   (19/19 sobre 1005bda, tras corregir P1-GRE-UI-001)
MOBILE_CRITICAL_ACTIONS = PASS   (acciones de OC a 375 px; ajustes, inventario, Kardex, EPP, GRE y reportes sin desborde)
BUSINESS_E2E            = PASS
CLEAN_INSTALL_1         = PASS
CLEAN_INSTALL_2         = PASS
UPGRADE_MIGRATIONS      = PASS   (C6→E8 30/30; D7 con EPP histórico→E8 82/82)
BACKUP_RESTORE          = PASS
STOCK_FIFO              = PASS
PURCHASES_PAYMENTS      = PASS
PARTIAL_RECEIPTS        = PASS
EPP_LIFECYCLE           = PASS
TENANT_ISOLATION        = PASS
AUTHORIZATION           = PASS
IDEMPOTENCY             = PASS
SUCCESSOR_CONTRACT      = PASS   (resellado tras la corrección: 84 archivos, 86/86 controles negativos, candidato inactivo)

UNRESOLVED_P0 = 0
UNRESOLVED_P1 = 0

TECHNICAL_CERTIFICATION = PASS

SOURCE_CODE_HEAD_CERTIFIED = 1005bda
EVIDENCE_COMMITS           = f18ad59, 1005bda, commit documental final (ver git log)

COMMERCIAL_READY = NO
V10_ACTIVE       = NO
REAL_DISPATCH    = DISABLED
SUNAT_REAL       = NOT_CONTACTED
```

## 3. Matriz de módulos

| Módulo | Verificación | Resultado |
|---|---|---|
| Instalación y configuración empresarial | Instalador normal, dos empresas desde vacío, sin rastros RHIDROPERU/DEMO; organizaciones, almacenes, áreas, usuarios, roles, módulos | PASS |
| Compras y pagos | Requerimiento → envío → cotización + documento → revisión → aprobación → OC → aprobación/envío/aceptación → pago con comprobante, todo por UI | PASS (UI) |
| Recepción física parcial | 4+2 por UI con seis roles, idempotencia, exceso, conflicto de clave, saldos invariables | PASS (UI) |
| Inventario / FIFO / Kardex | Lotes, FIFO más antiguo primero, ajustes ±, anulaciones, Kardex con estados, conciliación stock=lotes | PASS (UI) |
| Inventario físico | Conteo ciego por UI, revisión, cierre con ajuste, cola aplicada al cierre, guardián 409 de corte | PASS (UI) |
| Reportes / trazabilidad | Reporte de inventario, documento/motivo/usuario, auditoría, eventos del requerimiento, PDF de OC | PASS (UI) |
| EPP | Entrega, devolución parcial, custodia, inspección, autorización independiente, reincorporación a costo FIFO original, segunda entrega a otro trabajador | PASS (UI) |
| GRE | Integrada sintética y externa: registro, validaciones, documento, solicitud, verificación por otra persona, sin salida real | PASS (UI) |
| Seguridad | Autenticación, seis roles, módulos contratados, separación de empresas y proyectos | PASS |

## 4. Escenarios ejecutados y resultados

Conjuntos independientes; **no se suman** como suite única (hay solapamientos con las 481 y 100 históricas, que no se
reutilizaron como PASS de este gate).

| # | Escenario (ejecutor) | Código | Entorno | PASS | FAIL | Evidencia |
|---|---|---|---|---|---|---|
| 1 | Batería certificada dos instalaciones | 194efe7 | A+B desde vacío | 402 | 0 | `BATERIA_402.json` |
| 2 | Versiones fiscales | 194efe7 | tras batería | 6 | 0 | `FASE1_ESTADO_BATERIA.json` |
| 3 | Seis roles + recepción parcial UI | 194efe7 | A tras batería / A y B nuevas | 35 / 35+32 | 0 | `FASE1B_INSTALACIONES_NUEVAS.json` |
| 4 | Integridad referencial, conciliación, aislamiento final | 194efe7 | A+B tras operar | 2/2 | 0 | `FASE1_ESTADO_BATERIA.json` |
| 5 | Backup/restauración ampliado (todas las tablas) | 194efe7 | A+B tras operar | 2/2 | 0 | idem |
| 6 | Circuitos C/E/F API+UI | 194efe7 | A nueva | 35 | 0 | `CIRCUITOS_A.json` |
| 7 | Circuitos C/F sin módulo de inventario | 194efe7 | B nueva | 13 | 0 | `CIRCUITOS_B.json` |
| 8 | Upgrade C6→E8 | 194efe7 | C6 congelado `e2df19b` | 30 | 0 | `UPGRADE_C6_E8.json` |
| 9 | EPP D7→E8 + API + UI + aislamiento B | 194efe7 | D7 con EPP histórico | 82 | 0 | `EPP_D7_E8_SUITE.json` |
| 10 | EPP reincorporación/UI desde dos instalaciones vacías | 194efe7 | A nueva ×2 | 48 | 0 | `EPP_FINAL_FOCUS.json` |
| 11 | EPP aprobación seis roles y bypass | 194efe7 | A nueva | 13 | 0 | `EPP_APPROVAL_PERMISSIONS.json` |
| 12 | EPP FIFO entre proyectos | 194efe7 | A nueva | 4 | 0 | `EPP_PROJECT_SCOPE_AFTER.json` |
| 13 | **Compras por interfaz** (`certificacion_ui_compras_gre_v10`) | **1005bda** | B nueva | 33 | 0 | `UI_COMPRAS_GRE_FINAL.json`, `ui-compras-*.png` |
| 14 | **GRE externa por interfaz** (mismo ejecutor) | **1005bda** | B nueva, GRE integrada retirada por el operador | 19 | 0 | `UI_COMPRAS_GRE_FINAL.json`, `ui-gre-*.png` |
| 15 | Contrato sucesor candidato | 1005bda | estático | 86/86 | 0 | `SUCCESSOR_TRAS_FIX.log` |
| 16 | Gate oficial V6 estático + controles negativos | principal | — | PASS | — | `GATE_V6_PRINCIPAL.log` |
| 17 | Gate V6 sobre la rama | rama | — | FAIL esperado | | `GATE_V6_RAMA.log` (previsto por el sucesor) |

### Detalle de los recorridos finales (identificadores sintéticos)

Compras (empresa B, `admin.b`, 1440×900): `REQ-2026-000001` creado por formulario (BORRADOR, 10 UND) y enviado
(ENVIADO, eventos visibles) → cotización `COT-UI-0001` de 10 × 12,50 = S/ 125,00 (importe del servidor), documento
privado cargado, enviada a revisión y aprobada para pago sin generar pagos → OC `CLIENTE_B_LIMPIO OC-OP01-11-2026`
con empresa compradora explícita: subtotal 125,00, IGV 22,50, total 147,50; detalle consultable y PDF descargado
(`%PDF-`) → a **375×812**: Enviar a aprobación, Aprobar, Enviar al proveedor y Registrar aceptación (botones visibles
y utilizables, estado verificado en BD tras cada paso) → pago con comprobante `OP-UI-0001`: pagado 147,50, saldo 0,00,
estado PAGADA, un solo pago, formulario retirado tras pagar, sin ingreso de stock. Auditoría de la orden y eventos del
requerimiento registrados; sin excepciones ni respuestas 5xx.
Permisos: ALMACEN no ve Aprobar/Registrar pago/aceptación y la API le rechaza el pago; CONSULTA no registra pagos ni
aprueba cotizaciones; CONSULTA sí puede solicitar requerimientos, conforme a la matriz aprobada
(`bootstrap_authorization_rhidroperu_core_v1.py`: `CONSULTA → requerimientos.crear`).

GRE externa (empresa B sin GRE integrada, retirada por el CLI de operador): aviso visible "No equivale a una CDR";
validación HTML de serie bloquea el envío; RUC ajeno rechazado por el servidor; `EG01-501` registrada por formulario
(PENDIENTE, sin movimiento) → documento adjuntado por la pantalla → verificación solicitada (Pendiente de verificación,
"La verifica otra persona" para el registrador) → CONSULTA sin acciones en pantalla y 403 por API; ALMACEN no puede
verificar (403) → verificación manual por CONTABILIDAD desde la pantalla con constancia → Verificada manualmente,
verificador ≠ registrador. En todo momento `despacho_real_autorizado=false`, `equivale_a_cdr=false`, sin movimientos,
sin cambio de stock, sin filas en `gre_outbox_5e`; historial auditado (≥3 eventos). Listado sin desborde a 375 px.

### Intentos fallidos conservados y clasificados

- Recepción parcial B y circuitos B sobre el estado que deja la batería (inventario `EN_CONTEO` y cola E42/E43):
  fixture no aplicable; repetidos sobre instalaciones nuevas: PASS.
- `epp_returns_suite` intentos 1–2 y `epp_final_focus` intento 1: el ejecutor seleccionaba en el panel saliente;
  repetidos con estabilización documentada del ayudante CDP: PASS (P3-UI-003).
- Circuitos A: cinco intentos con defectos de la prueba propia (esperas DOM, confirmación, mayúsculas, botones
  solo-DEV, expectativa de bloqueo). Producto sin cambios.
- Recorridos de interfaz: intento 1 (limpieza de `localStorage` antes de navegar, defecto de la prueba); intento 2
  reveló **P1-GRE-UI-001** y una expectativa de permisos errónea de la prueba (CONSULTA sí solicita según la matriz).
  `ui-final-intento*` y `P1_GRE_MULTIPART_REPRODUCCION.json`. Resumen: `INTENTOS_FALLIDOS.json`.

## 5. Migraciones comprobadas

- Cadena completa desde vacío hasta `e8f9a0b1c2d3` en dos clústeres; esquemas idénticos A/B; 0 FK no validadas.
- C6 → E8: 88 tablas existentes con contenido exacto (SHA-256 por tabla); seis tablas nuevas vacías; filas históricas
  intactas tras operar; recepción parcial idempotente con saldos invariables; conciliación stock=lotes.
- D7 con EPP histórico → E8: ocho tablas históricas sin cambio; devolución/inspección/reincorporación sobre la base migrada.
- Recuperación sin downgrade: respaldo previo al upgrade restaurado con huella idéntica.
- Ninguna migración sobre DEMO 5195, piloto, QA ni principal. Sin downgrade destructivo.

## 6. Procesos empresariales (§5 del encargo)

| Circuito | API + BD real | Interfaz |
|---|---|---|
| A. Empresa nueva | PASS (instalador oficial, dos empresas) | Instalación por CLI por diseño; usuarios y operación posterior por UI |
| B. Requerimiento→cotización→OC→pago→recepción parcial→stock | PASS | PASS |
| C. Ingreso→movimientos→FIFO→ajustes→anulaciones→Kardex | PASS | PASS |
| D. EPP completo hasta otro trabajador | PASS | PASS |
| E. Inventario físico y conciliación | PASS | PASS |
| F. Reportes y trazabilidad | PASS | PASS |
| G. GRE sintética/externa simulada | PASS | PASS |

## 7. Seguridad e integridad

Autenticación, autorización por rol (seis roles en recepción y EPP; ALMACEN/CONSULTA sin aprobar ni pagar), módulos
contratados (B sin inventario físico: 403; HSE no contratado: 403; GRE integrada retirada: camino externo), separación
de organizaciones (tokens cruzados 401, sin rastros ajenos), separación de proyectos, idempotencia y doble envío,
concurrencia, duplicados (compra 409, anulación repetida, GRE duplicada 409, un solo pago), sobredevolución EPP
rechazada, autorización independiente EPP y GRE (verificador ≠ registrador), historial íntegro, consistencia
pagos/compras/almacén (pago no ingresa stock; saldos exactos), restricciones de activación real (sucesor inactivo,
gate V6 vigente, sin despacho real, GRE verificada sin CDR).

## 8. Backups

`pg_dump -Fc` + `pg_restore --exit-on-error` en A y B tras toda la operación: huella SHA-256 idéntica en 94 tablas,
misma revisión, triggers iguales, 0 FK no validadas, API opera sobre la restaurada con el mismo stock. Suites
`backup_a/b`: 6+6 PASS. Respaldo previo al upgrade C6 restaurable con contenido exacto.

## 9. Defectos

- **P1-GRE-UI-001 — RESUELTO en `1005bda`.** Reproducción mínima: empresa sin GRE integrada → GRE externa registrada →
  "Adjuntar documento" en pantalla → 422 "Field required" (igual en "Registrar resultado"). Causa: `api` declara
  `Content-Type: application/json` por defecto y `GreExternasPage` enviaba `FormData` sin sobrescribirlo, por lo que
  axios lo serializaba como JSON. Impacto: el circuito G no podía completarse por interfaz (sin efecto en integridad ni
  seguridad; la API y la suite `externa` estaban correctas). Corrección mínima con el mismo patrón que cotizaciones y
  pagos; otras subidas revisadas ya tratan la cabecera. Verificado por el recorrido 14 (19/19).
- **P2-INV-002** (reclasificado desde P3 por impacto observado). Ajustes manuales y anulaciones se admiten con un
  inventario físico abierto; el cierre se bloquea con 409 hasta revertirlos o cancelar el inventario. Integridad
  protegida; impacto operativo recuperable. Compras, entregas y devoluciones sí se encolan.
- **P3-UI-001.** "Ajuste de inventario" habilitado antes de cargar el almacén operativo: un clic temprano muestra
  "Request failed with status code 422". Sin efecto en datos; reintento correcto.
- **P3-UI-003.** EPP: selección de trabajador perdida por el ejecutor histórico justo tras cambiar de pestaña; no
  reproducida con instrumentación ni sondas a 1440/375; sin escritura posible sin revisión y confirmación.
- Retirado: botones "Generar datos de prueba"/"Rellenar con stock actual" solo existen en desarrollo.
- Barrido histórico de pytest (`HISTORICAL_FAILURES.md`): NOT_RUN en este gate; clasificación previa vigente.

P2 y P3 no bloquean el gate y no se corrigieron (congelamiento funcional).

## 10. Riesgos y limitaciones

- Gate oficial V6 en modo pleno reservado al operador autorizado (NOT_RUN). Validación tributaria real y migración
  persistente son gates separados. La verificación manual de GRE externa no equivale a una CDR.
- La instancia 5210 conserva una versión anterior y no se actualizó. Las pruebas de interfaz usaron instancias
  temporales `http://127.0.0.1:5291`, `:5293` y `:5294` (vite preview de `frontend/dist` compilado desde el HEAD
  correspondiente, API 8041/8042, clústeres desechables 55481/55482), todas detenidas.
- La instalación de la empresa se hace por CLI del instalador oficial (diseño vigente), no por pantalla.
- Ayudantes de prueba con tiempos ajustados para la UI EPP (documentado); el producto no cambió por ello.

## 11. Reproducción

Desde `D:/KardexIntegracionV10`, con `CERT_V10_OUT=D:/KardexCertificacionV10` y el Python del principal; PostgreSQL 18;
puertos libres 55481/55482, 8041/8042, 5291/5293/5294; `frontend/dist` compilado desde HEAD (`npm run build`):

```
python .kardex-ai/tools/v10_consolidacion/certificacion_redirigir_v10.py .kardex-ai/tools/v10_consolidacion/certificacion_limpia_v10.py
python .kardex-ai/tools/v10_consolidacion/certificacion_redirigir_v10.py .kardex-ai/tools/v10_consolidacion/certificacion_reintento_v10.py
python .kardex-ai/tools/v10_consolidacion/certificacion_redirigir_v10.py .kardex-ai/tools/v10_consolidacion/certificacion_upgrade_v10.py
python .kardex-ai/tools/v10_consolidacion/certificacion_cdp_estable_v10.py .kardex-ai/tools/v10_consolidacion/epp_returns_suite_v10.py
python .kardex-ai/tools/v10_consolidacion/certificacion_cdp_estable_v10.py .kardex-ai/tools/v10_consolidacion/epp_final_focus_v10.py
python .kardex-ai/tools/v10_consolidacion/certificacion_redirigir_v10.py .kardex-ai/tools/v10_consolidacion/epp_approval_permissions_v10.py
python .kardex-ai/tools/v10_consolidacion/certificacion_redirigir_v10.py .kardex-ai/tools/v10_consolidacion/epp_project_consumption_v10.py before   (luego after)
python .kardex-ai/tools/v10_consolidacion/certificacion_redirigir_v10.py .kardex-ai/tools/v10_consolidacion/certificacion_ui_compras_gre_v10.py
python .kardex-ai/tools/kardex_v10_1_successor_contract.py verificar --negative-controls
```

`certificacion_redirigir_v10.py` ejecuta los ejecutores históricos sin modificarlos y redirige su evidencia; los
directorios de cierres anteriores quedan intactos. Cada clúster tiene recibo con identidad, puerto y propósito;
parada verificada y eliminación en `finally`. Evidencia completa: `D:/KardexCertificacionV10`. Copia compacta con
manifiesto SHA-256: `.kardex-ai/evidence/v10_certificacion/`. Índice Graphify actualizado sobre `1005bda`.

## 12. Recomendación técnica

Gate 1 de certificación técnica: **PASS** sobre el código `1005bda`, sin P0/P1 abiertos y con todos los circuitos
críticos verificados por API, base de datos e interfaz. Kardex V10 está técnicamente listo para el **gate tributario**
(requiere autorización independiente) y, después, para un piloto controlado. `COMMERCIAL_READY=NO`. P2-INV-002 y los
P3 pueden planificarse antes del piloto sin bloquear el gate tributario.
