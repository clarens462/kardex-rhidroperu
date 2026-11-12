# V10 — UAT-010: Áreas de la empresa

Estas pruebas se ejecutan **solo** en una instancia desechable con datos ficticios, como `DEV_UAT010_AREAS`:
- carpeta `D:/KardexDevUAT010`;
- PG 55701, API 8121, web 5301.

Nunca se ejecutan en OWNER_UAT 5230, DEV_UAT009B 5291, DEMO, piloto, QA ni principal.

## Herramientas reutilizadas

Se reutilizan las herramientas de instancia de UAT-009B, copiadas a la carpeta de la instancia:
- `preparar_uat.py`, `sembrar_uat.py`, `sembrar_uat009.py` y `sembrar_uat009b.py`;
- `restaurar_sembrada.py`, que ahora recibe el nombre del respaldo;
- `control_dev.py`, `correr_e2e.py` (que además pasa `PW_ADMIN2`), `lanzar_api_auditada.py` y `cliente_http.py`.

`uat.py` se copia aquí porque usa **dos fases**:
- con `UAT010_FASE=BASE`, la instancia se instala y siembra con el código histórico `329b3eb` (worktree `D:/KardexFixUAT009B`, sin cambios);
- sin la variable, corre con la rama `feat/uat-010-areas`.

## Archivos

| Archivo | Qué hace |
|---|---|
| `sembrar_historico_uat010.py` | Con el código `329b3eb`, por API: trabajadores con texto libre en «area» (algunos parecidos a áreas futuras), inactivos, la configuración `OPERACIONES` con lista y `admin2.uat` (ADMIN sin `almacenes.editar`) |
| `migracion_historica_uat010.py` | Migración `c0d1e2f3a4b5` sobre una copia con históricos (29 casos):<br>• filas idénticas;<br>• nada asignado por texto;<br>• **permisos efectivos de todos los usuarios con `evaluar_permiso`** antes y después (solo `areas.ver` para ADMIN y `areas.gestionar` para el gestor actual);<br>• guardas de la base;<br>• `downgrade` y nuevo `upgrade` |
| `actualizar_a_uat010.py` | Aplica la migración a la base de la instancia (antes respalda la base histórica) y construye el frontend |
| `instalacion_limpia_uat010.py` | Instalador normal sobre una base vacía (13 casos): 141 permisos, solo las áreas del sistema, `areas.ver` solo en el rol ADMIN y un único gestor inicial RESTRICTED |
| `aceptacion_uat010.py` | API, 90 casos: permisos sin escalada, CRUD, jerarquía, trabajadores, usuarios, desactivación segura, configuración, catálogos (investigación B), aislamiento, auditoría, concurrencia y reintentos, y permisos efectivos idénticos al final. Es destructiva: después se restaura `migrada_uat010.dump` |
| `sembrar_areas_uat010.py` | Escenario de aceptación por la API de UAT-010. Guarda `sembrada_uat010.dump` |
| `e2e_uat010.cjs` | Navegador, 53 casos: los cuatro recorridos, desactivación con reasignación, solo lectura, sin acceso, ruta anterior, teclado, calidad visual y scroll a 1440, 1280, 1024 y 390 px |
| `pytest_uat010.py` | Suites del backend afectadas sobre una base limpia. Con `--base` corre lo mismo con el código `329b3eb` para comparar |

## Orden

1. `UAT010_FASE=BASE`, en este orden:
   - `preparar_uat.py`;
   - `sembrar_uat.py demo`;
   - `sembrar_uat009.py`;
   - `sembrar_uat009b.py`;
   - `sembrar_historico_uat010.py`.
2. `migracion_historica_uat010.py`, luego `actualizar_a_uat010.py` y después respaldar `migrada_uat010.dump`.
3. `aceptacion_uat010.py`, `instalacion_limpia_uat010.py` y `pytest_uat010.py`, este último también con `--base`.
4. `restaurar_sembrada.py migrada_uat010.dump`, luego `sembrar_areas_uat010.py`.
5. `correr_e2e.py e2e_uat010.cjs <salida>`.
6. Regresiones de UAT-009 y UAT-009B, y el recorrido de UAT-003 con `/maestros/areas`.
7. `restaurar_sembrada.py` para entregar la instancia limpia.
