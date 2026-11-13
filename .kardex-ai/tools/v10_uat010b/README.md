# V10: UAT-010B, alcance de requerimientos por área

Estas pruebas se ejecutan **solo** en la instancia desechable `DEV_UAT010B_REQUERIMIENTOS`, con datos ficticios:
- carpeta `D:/KardexDevUAT010B`;
- PG 55711, API 8131, web 5311.

Nunca se ejecutan en OWNER_UAT 5230, DEV_UAT010 5301, DEV_UAT009B 5291, DEMO, piloto, QA ni principal.

## Herramientas reutilizadas

Se reutilizan las de UAT-010, copiadas a la carpeta de la instancia y adaptadas a sus rutas y puertos:
- `cliente_http.py`, `lanzar_api_auditada.py`, `control_dev.py` y `correr_e2e.py`;
- `restaurar_sembrada.py`, que por defecto restaura `migrada_uat010b.dump`;
- `cliente_uat.json`, `auditor_scroll.js` y `vite.uat.config.mjs`.

`uat.py` se versiona aquí. Con `UAT010B_FASE=BASE` apunta al código certificado `5bd889d` (`D:/KardexFixUAT010`).

## Archivos

| Archivo | Qué hace |
|---|---|
| `preparar_revision_uat010b.py` | Crea el clúster con credenciales nuevas y restaura la base aprobada de UAT-010 (`sembrada_uat010.dump`). De 5301 solo lee el respaldo y las claves DPAPI de las cuentas ficticias |
| `migracion_historica_uat010b.py` | Se ejecuta con la instancia todavía en `c0d1e2f3a4b5`. Sobre una copia aplica `d1e2f3a4b5c6` y comprueba: huellas de filas, permisos efectivos de todos los usuarios con el motor real, `CHECK`, guardas de la reversión, `downgrade` y nuevo `upgrade` |
| `migrar_a_uat010b.py` | Respalda `historico_uat010_5bd889d.dump`, migra, guarda `migrada_uat010b.dump`, construye la web e inicia la instancia |
| `aceptacion_uat010b.py` | API, 69 casos, incluidas las pruebas de bloqueo deterministas y de carrera. Es destructiva: después se restaura |
| `carrera_antes_despues_uat010b.py` | La misma carrera contra 5bd889d (API temporal en 8132) y contra la rama. Es destructiva |
| `instalacion_limpia_uat010b.py` | Instalador normal sobre una base vacía: 142 permisos, el permiso nuevo sin concesiones y la política apagada |
| `e2e_uat010b.cjs` | Navegador: política, excepciones, nuevo requerimiento filtrado, solo lectura, teclado y anchos de escritorio y móvil |
| `sonda_excepcion.cjs` | UI-01, solo lectura: lista completa del selector de «Agregar excepción», búsqueda, requisitos de «Otorgar excepción» y estado vacío a 1440, 1280, 1024 y 390 px (`FASE=ANTES\|DESPUES`). Cierra con Cancelar |
| `regresion_ui01.cjs` | UI-01, solo lectura: teclado, foco, Escape, calidad y scroll del diálogo, y estilos de `.ar-productos` sin cambios |
| `sonda_productos.cjs` | Hallazgo UI-02, solo lectura: mide «Elegir productos» en 7 tamaños. Solo en su navegador muestra el catálogo como «Solo una lista»; no envía escrituras |

## Orden

1. `preparar_revision_uat010b.py`.
2. `migracion_historica_uat010b.py`.
3. `migrar_a_uat010b.py`.
4. `aceptacion_uat010b.py`, luego `restaurar_sembrada.py`.
5. `carrera_antes_despues_uat010b.py`, luego `restaurar_sembrada.py`.
6. `instalacion_limpia_uat010b.py`.
7. `correr_e2e.py e2e_uat010b.cjs <salida>`, luego `restaurar_sembrada.py`.
8. Regresión de UAT-010:
   - `regresion_uat010.py`: API, 90 casos. Solo cambia la cabeza esperada.
   - `restaurar_sembrada.py`, luego `regresion_e2e_uat010.py <salida>`: navegador, 53 casos. Única sustitución: la aserción de la corrección B.
9. `restaurar_sembrada.py`, luego `riesgos_uat010b.py`: riesgos A (asociación almacén–área) y B (catálogo), con la API temporal de 5bd889d en 8132.
10. `pytest_uat010b.py` y `pytest_uat010b.py --base`. Con `--solo-mt` corren solo las dos suites multiempresa, que necesitan el arnés MT-10.
11. `restaurar_sembrada.py` para entregar la instancia limpia.

El E2E necesita `CHROMIUM_EXE=<ms-playwright>/chromium-1248/chrome-win64/chrome.exe` y al menos 5 GB de RAM libre. Ejecutar un paso a la vez.

## Plan de reversión

Lo hace el propietario u operador autorizado, en este orden, y cada paso se puede detener:

1. **Volver al comportamiento histórico sin desplegar nada.**
   - En Áreas → Requerimientos, marcar «Cualquier usuario con permiso…» en cada área restringida.
   - Revocar las excepciones.
   - Todo queda auditado.
   - Comprobar con SQL de solo lectura: `SELECT count(*) FROM areas_requerimiento WHERE solo_usuarios_area`, que debe dar 0, y las concesiones activas de `requerimientos.crear_otras_areas`, que también deben dar 0.
2. **Revertir el esquema:** `alembic downgrade c0d1e2f3a4b5`.
   - Se detiene sola si el paso 1 no se completó; no hay reversión silenciosa que amplíe el acceso.
   - Quita la columna, el `CHECK`, el permiso, sus tipos de alcance y las concesiones ya revocadas. Su historia queda en `auditoria`.
3. **Revertir el código:** volver a `5bd889d` (descartar la rama o `git revert` de sus commits).
   - El contrato sucesor vuelve a su sello anterior junto con el código.
4. **Instancia de revisión:**
   - `control_dev.py detener`;
   - borrar `D:/KardexDevUAT010B`, que es desechable (ver `RECEIPT.json`);
   - `git worktree remove D:/KardexFixUAT010B`.

Si el paso 3 se aplica sin los pasos 1 y 2, el código de 5bd889d ignora la columna y el permiso: el comportamiento es el histórico, sin errores. Es seguro, pero deja datos sin uso, así que conviene hacer también el paso 2.
