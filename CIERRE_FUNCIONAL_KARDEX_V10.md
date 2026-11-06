# Cierre funcional Kardex V10

Fecha: 2026-11-06. Candidato `work/v10-consolidacion`, recuperado desde bcacb39. HYBRID V2 aprobado provisionalmente y congelado. Este informe no autoriza lanzamiento, migraciones persistentes ni operaciones tributarias reales.

## Resultado

FUNCTIONAL_CLOSURE=PARTIAL. Los procesos independientes de configuración, compras, inventario y entregas sintéticas tienen evidencia real. Permanece un P1 de alcance HSE: devolución EPP por trabajador sin implementación y con política pendiente. No se usa devolución general, ajuste ni entrega negativa como sustituto. No se declara HSE completo ni disponibilidad comercial.

| Módulo | Proceso | Resultado esperado | Resultado comprobado | Estado | Defecto detectado | Corrección | Evidencia | Bloqueo comercial restante |
|---|---|---|---|---|---|---|---|---|
| Empresa | Configuración inicial | Empresa fiscal, administrador, roles, módulos, almacenes, áreas, usuarios y catálogos propios | Dos PostgreSQL vacíos instalados con configuraciones distintas; sin seed.dump, almacenes empresariales heredados ni datos cruzados | PASS | Dependencias empresariales investigadas; ninguna bloqueante reproducida en este corte | Instalador y configuración autorizada reutilizados; sin crear recursos ficticios ocultos | FINAL_INTEGRAL.json, verificaciones A/B y operar_a/b | Certificación de instalación comercial separada |
| Compras | Requerimiento → cotización → orden → autorización → pago → recepción | Flujo completo, documentos, historial, saldos y stock coherentes | API/PostgreSQL reales en ambas empresas; recepción también por navegador; orden antigua fuera de primeros100 requerimientos visible | PASS | P1-REC-001 y P1-OC-001 | Recepción por interfaz y refresco bloqueante; recorrer páginas existentes de requerimientos con concurrencia acotada | operar_a/b; RECEIPT_FOCUS.json; ORDERS_FOCUS.json | Ninguno nuevo en el corte probado |
| Compras | Identidad fiscal compradora | Elección explícita, snapshot inmutable, sin inferir por proyecto ni alterar legado | Principal/vinculada, negativas de tenant/inactiva/incompleta, selección sin valor inicial, PDF estable, versiones heredan identidad | PASS | P0-FISCAL-001: PDF dependía del maestro vigente | C6 aditiva, snapshot, selector autorizado; legado sin snapshot no genera nuevo PDF inferido | FISCAL_FOCUS.json; FINAL_EXTRA.json; contrato candidato | Validación tributaria real independiente |
| Compras | Pagos | Importes, saldo y permisos correctos | Pagos parciales, documentos e historial; recepción física no modifica importe pagado | PASS | Sin nuevo defecto financiero reproducido | Preservar cálculo y controles vigentes | operar_a/b; RECEIPT_FOCUS.json; PHYSICAL_RECEIPT_FINAL_a/b.json | Ninguno nuevo en el corte probado |
| Compras | Recepción física parcial F11 | Pago6 → recibir4 → saldo2 → recibir2; una sola aplicación | Migración C6→D7, reservas en inventario, idempotencia, concurrencia, anulación y costos trazables; UI escritorio/móvil | PASS | P1-REC-002: solo admitía recepción íntegra por pago | D7 aditiva, relación pago/detalle/recepción/movimiento, POST ampliado e interfaz existente | PARTIAL_FOCUS.json; PARTIAL_CONCURRENCY.json; PARTIAL_UI.json; PHYSICAL_RECEIPT_FINAL_a/b.json | Ninguno nuevo en el corte probado |
| Inventario | Stock, lotes, FIFO, ajustes, anulaciones | Saldos exactos y reversión única sin alterar FIFO consumido | Compras, entregas, devoluciones generales, ajustes y anulaciones reales; pruebas de concurrencia y repetición | PASS | Bloqueos necesarios en anulación de compra parcial | Bloquear pago, lote y stock; reabrir solo cantidad anulada | operar_a/b; gre_a/b; PARTIAL_CONCURRENCY.json | Mantener conciliación al migrar instalaciones antiguas |
| Inventario | Inventario físico y cola | Cierre con conteos; reserva sin stock anticipado; aplicar una vez | Cierres y cola reales, actor original preservado; cantidad/costo alterados rechazados con rollback | PASS | Integridad de resultado de cola parcial debía verificarse | Comparar productos, cantidades y costos reales contra aceptación inmutable | cola_a/b; PARTIAL_CONCURRENCY.json; PHYSICAL_RECEIPT_FINAL_a.json | No certifica una interfaz de cancelación de cola corrupta |
| Entregas | GRE externa y sintética | Guardián, permisos, reintentos, concurrencia, descuento y restitución únicos | GRE en ambas empresas,56 verificaciones externas, worker/CDR simulados; sin comunicación SUNAT | PASS | Ninguno nuevo reproducido | Preservar controles congelados y DESPACHO_REAL_AUTORIZADO=False | gre_a/b; externa; worker_cdr_a | Gate tributario oficial obligatorio antes de operaciones reales |
| HSE | Entrega/dotación EPP y reposición | Almacén configurable, trabajador/proyecto/documento/lotes/costos y trazabilidad | Entregas y reposición probadas cuando contratadas; denegación en empresa sin módulo | PASS | Ninguno nuevo reproducido en entregas | Reutilizar implementación vigente | hse_a/b; reposicion_hse_a | No incluye devolución EPP |
| HSE | Devolución EPP por trabajador | Hecho enlazado a dotación, condición, inspección, destino y auditoría | Diseño recuperado/documentado; flujo específico no implementado | PARTIAL | P1-EPP-001 abierto | No programar reintegro ni modificar FIFO histórico; esperar política aprobada | .kardex-ai/DISENO_DEVOLUCIONES_EPP_V10.md | Política y alcance de devolución/reutilización; implementación y pruebas posteriores |
| Maestros | Catálogo >100 productos | Buscar/paginar en servidor y seleccionar fuera de primera página |135 productos, páginas50/50/35; producto101 guardado por UI y135 encontrado por búsqueda | PASS | P1-CAT-001: consumidores limitados a primera página | Paginación optativa compatible; controles ERP en consumidores, sin cargar catálogo completo | CATALOG_FOCUS.json; pruebas de permisos del catálogo | Ninguno nuevo en el corte probado |
| Seguridad | Roles, permisos, tenant y módulos | Límites existentes sin ampliación | Cruce entre empresas rechazado; seis roles comparados en recepción; módulo no contratado denegado | PASS | Ninguno abierto reproducido | Mantener composición de permisos y asignación de proyectos | cruce; areas; SIX_ROLE_PHYSICAL_RECEIPT_a/b.json | Gate activo pleno pendiente del operador autorizado |
| Consultas | Kardex, reportes, documentos e historial | Datos consistentes con movimientos y saldos | Consultas API/PDF reales y batería otros; documentos fiscales desde snapshot | PASS | PDF histórico infería datos actuales, corregido arriba | Conservar documentos/filas antiguas; no backfill | operar_a/b; otros; FISCAL_FOCUS.json | No equivale a auditoría tributaria oficial |

## Evidencia y reproducción

Evidencia principal: `D:/KardexCierreFuncionalV10`. Resumen compacto recuperable: `.kardex-ai/evidence/v10_funcional/`.

- Batería final:402 PASS,0 FAIL,0 ERROR,0 SKIP. `D:/KardexV10Local/evidencia/limpio/cierre-funcional-final/RESULTADOS.json`; copia compacta FINAL_INTEGRAL.json. El HEAD anotado es e2df19b, con D7 aún sin commit: FINAL_TESTED_SOURCES.json identifica los bytes efectivamente probados.
- Pruebas focalizadas previas: fiscal21, catálogo18, recepción por pagos18, órdenes voluminosas6. Son conjuntos independientes, parcialmente solapados; no sumarlos como una suite global sin duplicados.
- Compatibilidad C6→D7:23 comprobaciones API/migración y16 concurrencia/anulación/cola. Nueve tablas históricas conservan sus SHA256. UI aislada adicional15 PASS. El replay combinado R3 terminó por un diagnóstico de desborde; se conserva como intento fallido. La UI posterior corregida tiene su resultado independiente, no se renombra R3 como PASS.
- Versiones fiscales:6 PASS reales, incluidas herencia de snapshot y conservación con maestro inactivo. Las comprobaciones adicionales de seis roles, alteración de cola y UI tienen35 PASS en A y32 PASS en B, en FINAL_EXTRA_RECHECK.json y PHYSICAL_RECEIPT_FINAL_a/b.json. La cola parcial válida, reintento y anulación se comprobaron de nuevo con el control final de resultado:6 PASS en PARTIAL_QUEUE_FINAL.json. Total del corte final:402+6+35+32+6=481 verificaciones runtime PASS, sin FAIL/ERROR/SKIP en los resultados finales aplicables; los intentos fallidos del diagnóstico se conservan por separado.
- Backend real, frontend compilado y PostgreSQL18 desechable. No se certificó un proceso esencial solo mediante mocks. Compilación/typecheck: BUILD_FINAL.log.
- Reproducir con el Python existente del principal: `.kardex-ai/tools/v10_consolidacion/final_clean_suite_v10.py`. Usa los instaladores/fixtures vigentes, puertos55481/55482 y API8041/8042; requiere que estén libres y que no existan los directorios temporales. Limpieza en finally con recibos e identidad del servidor.
- Repetir solo extras: `final_extra_suite_v10.py`. Compatibilidad reproducible: `partial_replay_v10.py`, con overlay acotado de7 fuentes del commit e2df19b y ubicaciones de migraciones C6. No copia el backend completo ni usa backups empresariales.
- Las capturas finales nativas están en el mismo directorio externo: fiscal-compradora-1440/375.png, catalogo-pagina3-1440/375.png, ordenes-volumen-1440/375.png, recepcion-parcial-a-1440/375.png, recepcion-parcial-b-1440/375.png y sus sufijos375-confirmar. No iniciar una nueva ola estética.

## Clasificación de fallos y límites

Se conservaron los reportes históricos; no se eliminaron tests, relajaron negativas de seguridad ni convirtieron fallos en SKIP. El barrido histórico conserva120 PASS,11 FAIL,3 ERROR,70 SKIP y una deselección; no se reinterpretan como PASS actuales. La clasificación exacta está en `.kardex-ai/evidence/v10_consolidacion/HISTORICAL_FAILURES.md`: dos aserciones LOGIN afectadas por auditoría residual; siete diagnósticos sin privilegio para leer gre5e_worker_scope; tres fixtures que cuentan guardias de forma obsoleta; dos catálogos que intentan enviar tenant_id prohibido;70 SKIP con guardas de QA protegida y un caso junction separado. Ese informe es histórico: su afirmación de backend inalterado en5da3128 no describe este candidato C6/D7. Se mantienen los controles de seguridad; no se certifica toda la suite histórica por inferencia.

Producto corregido: identidad fiscal mutable, selección truncada de catálogo/órdenes, recepción ordinaria ausente de UI, carrera durante refresco, falta de parcialidad física y desborde del diálogo que impedía revisar cantidades. El último ajuste reutiliza la variante amplia existente; no cambia HYBRID V2. Un import inicial incorrecto del modelo Cotizacion en la implementación nueva fue corregido antes de la ejecución válida; no se clasifica como un defecto del fixture.

Fixtures/ejecutor: área restringida no asociada, selector de diálogo nativo, formato de respuestas CDP, overlay C6 con segunda ubicación de migraciones y sintaxis generada. Corregidos y repetidos en su ámbito. Los errores anteriores se preservan, sin atribuirlos a datos antiguos. El diagnóstico de corrupción de cola esperaba200+ERROR; el contrato real devuelve409 y revierte el cierre completo. La nueva aserción exige rechazo, inventario sin cerrar, cola pendiente y ausencia de stock/lotes/vínculo de movimiento; no se cambió el producto para satisfacer el ejecutor.

Prueba antigua obsoleta: esperaba PDF503 tras borrar el perfil actual. El contrato aprobado ahora exige PDF200 idéntico al snapshot. Se adapta solo esa aserción en ab_funcional_v10.py; el archivo histórico permanece intacto. La selección fiscal del fixture usa explícitamente la entidad configurada, sin introducir un valor predeterminado en el producto.

P2/P3: fuera de este cierre; no se realiza otra exploración estética. La regresión del diálogo amplio cubre también la vista previa de importación de Productos, sin subir archivos ni alterar stock.

## Bloqueos exactos y protección

UNRESOLVED_P0=0 dentro del alcance probado. UNRESOLVED_P1=1: P1-EPP-001. La política de reutilización no aprobada y la trazabilidad de devolución sin implementar son pendientes explícitos; no impiden certificar por separado los procesos independientes.

Antes de una futura migración persistente se debe inventariar la cola de salidas heredadas de la base destino, validar compatibilidad en clon y ejecutar el gate oficial por el operador autorizado. No se han inspeccionado ni modificado bases persistentes para fabricar esa certificación. No se ejecutó downgrade destructivo.

Desarrollo5210 conserva el proceso y la distribución anteriores; no sirve este candidato D7. Las UI de ensayo usaron5291 contra APIs desechables y se detuvieron al terminar. Para revisar el código final navegable debe recrearse el fixture de ensayo; este informe no autoriza migrar5210.

La comprobación de recuperación detectó12 fuentes anteriores cuyos finales de línea eran alterados por core.autocrlf. Se añadió .gitattributes únicamente para los75 archivos sellados, sin modificar bytes de fuentes:75/75 coinciden tanto con autocrlf=true como false. El sucesor candidato incluye esa configuración y detecta también nuevos archivos en staging; los contratos congelados quedan intactos. El contrato sucesor se conserva CANDIDATO, inactivo y separado del gate oficial V6. No se modifican contratos congelados, master ni commits anteriores. No se hizo push, merge o activación. Los cambios previos sin confirmar permanecen fuera de los commits nuevos.

```text
COMPANY_ONBOARDING=PASS
PURCHASES_END_TO_END=PASS
PURCHASER_FISCAL_IDENTITY=PASS
PAYMENTS=PASS
RECEIPTS=PASS
STOCK_FIFO=PASS
PHYSICAL_INVENTORY=PASS
EXTERNAL_GRE_SIMULATION=PASS
HSE_OPTIONAL_MODULE=PARTIAL
EPP_DELIVERY=PASS
EPP_RETURN_TRACEABILITY=NOT_IMPLEMENTED
EPP_RETURNS_POLICY=PENDING_APPROVAL
EPP_REUSE_POLICY=PENDING_APPROVAL
EPP_STOCK_REINTEGRATION=DISABLED
LARGE_PRODUCT_CATALOG=PASS
USER_PERMISSIONS=PASS
REPORTS=PASS
UNRESOLVED_P0=0
UNRESOLVED_P1=1
FUNCTIONAL_CLOSURE=PARTIAL
V10_ACTIVE=NO
DEMO_5195=UNCHANGED
SUNAT_REAL=NOT_CONTACTED
REAL_DISPATCH=DISABLED
COMMERCIAL_READY=NO
```

LOCAL_COMMITS=bb3b2e9,353ba80,c72152b,e2df19b,568c0d0,abc0d63 (más el commit local de este informe/evidencias; su hash final está en el checkpoint externo).

Commits y control final de procesos/disco: ver CHECKPOINT.json y CLOSURE_AUDIT.json de la evidencia compacta. El cierre queda detenido antes de cualquier instalación o funcionalidad tributaria real.
