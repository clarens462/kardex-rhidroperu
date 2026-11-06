# Evidencia funcional V10 — 2026-11-06

Resultado: FUNCTIONAL_CLOSURE=PARTIAL; un P1 abierto de devolución EPP, cuya política sigue pendiente. No autoriza lanzamiento, instalación persistente, despacho real ni contacto SUNAT.

La matriz y los bloqueos están en `../../../CIERRE_FUNCIONAL_KARDEX_V10.md`. Las fuentes y el sello corresponden al candidato probado, no al proceso antiguo que sigue atendiendo5210.

## Contabilidad final aplicable

- FINAL_INTEGRAL.json:402 PASS,0 FAIL,0 ERROR,0 SKIP; PostgreSQL vacío A/B, esquemas iguales, datos empresariales independientes y suites vigentes.
- FINAL_EXTRA.json:6 PASS de versiones y snapshot fiscal. Este JSON conserva únicamente el bloque finalizado del primer ejecutor.
- FINAL_EXTRA_RECHECK.json:35 PASS A y32 PASS B de roles, cola alterada, recepción4+2 por UI, teclado, saldos, lotes y diálogo amplio de Productos.
- PARTIAL_QUEUE_FINAL.json:6 PASS de cola parcial válida, resultado exacto, repetición y anulación. Limpieza ELIMINADO.
- FINAL_COUNTS.json:481 PASS finales en total. Los focos anteriores y controles estáticos no se añaden a ese total.
- SUCCESSOR_FINAL.log:75 archivos sellados,70/70 controles negativos, invariantes V10 PASS; CANDIDATO inactivo. ACTIVE_GATE_FINAL.log es la verificación estática del gate oficial en el principal; su modo pleno queda PENDING.

## Intentos y resultados independientes

FINAL_CLEAN_SUITE.log incluye402 PASS de la batería integral y, después, un primer intento de extras que falló por esperar un cierre exitoso con fila ERROR. El contrato real rechazó con409 y rollback completo. No se presenta ese proceso combinado como exit0: los extras corregidos se certifican por sus resultados independientes anteriores. Los demás intentos del ejecutor permanecen en D:/KardexCierreFuncionalV10; no se borran ni se suman como pruebas finales.

PARTIAL_FOCUS.json y PARTIAL_CONCURRENCY.json documentan23+16 comprobaciones reales desde C6. LEGACY_C6_FIXTURE.json conserva hashes históricos previos y el origen reproducible; D7 no hace backfill. PARTIAL_UI.json conserva el ensayo independiente15 PASS posterior al desborde corregido. Los logs REPLAY_* conservan sus resultados de fase; no implican que todo el replay antiguo hubiese terminado exitosamente.

FISCAL_FOCUS.json, CATALOG_FOCUS.json, RECEIPT_FOCUS.json y ORDERS_FOCUS.json son focos previos21/18/18/6. La clasificación de la suite histórica completa se conserva en ../v10_consolidacion/HISTORICAL_FAILURES.md y no equivale a una certificación nueva de esa suite.

## Recuperación y protección

FINAL_TESTED_SOURCES.json identifica fuentes, configuración y ejecutores. CHECKOUT_REPRODUCIBILITY.json comprueba igualdad byte a byte de75 archivos con autocrlf=true/false; .gitattributes evita conversiones accidentales sin cambiar las fuentes. El contrato candidato también incluye archivos nuevos ya staged.

FINAL_CLEANUP.json, FINAL_EXTRA_CLEANUP.json, PARTIAL_QUEUE_FINAL.json y CLOSURE_AUDIT.json acreditan parada y eliminación de los clústeres propios por identidad/recibo, sin tocar otros. PROTECTION_FINAL.json comprueba master057678f, sus174 cambios y434 entradas sin seguimiento previas, y los hashes de trabajo ajeno preservado. GRAPHIFY_FINAL.log confirma índice vigente sin símbolos faltantes ni nodos obsoletos.

Solo datos sintéticos; sin contraseñas, sesiones, cookies, tokens ni dumps. Las cuatro capturas incluidas conservan1440×900 y375×812 nativos; las demás están en D:/KardexCierreFuncionalV10. Los scripts reutilizables están en ../../tools/v10_consolidacion/.
