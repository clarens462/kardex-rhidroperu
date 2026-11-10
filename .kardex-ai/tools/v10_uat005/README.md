# V10 — UAT-005: autocompletado de la GRE simulada desde los maestros

Estas pruebas se ejecutan **solo** en una instancia desechable con datos ficticios, como `DEV_UAT005_GRE_AUTOFILL`:
- carpeta `D:/KardexDevUAT005`;
- PG 55660, API 8105, web 5260.

Nunca en OWNER_UAT, DEMO, piloto, QA ni principal.

Los scripts usan las mismas herramientas de instancia que UAT-004: `uat.py`, `restaurar_sembrada.py`, `correr_e2e.py` y `lanzar_api_auditada.py`, en `../v10_uat004/`. Se copian a `herramientas/` y se ejecutan desde allí.

| Archivo | Qué comprueba |
|---|---|
| `capturas_antes.cjs` | Capturas ANTES del formulario de UAT-004, sin emitir nada. Se toman antes de cambiar el código de la instancia. |
| `historico_uat004.py` | Antes de migrar, emite y acepta una GRE simulada con el cliente de UAT-004 y guarda su PDF y la huella de su fila. Sirve para comprobar que los documentos anteriores no cambian. |
| `migracion_historica_uat005.py` | Migración `b6c7d8e9f0a1` sobre una copia con históricos, que se borra al terminar:<br>• filas idénticas;<br>• columnas nuevas nulas, sin valores ficticios;<br>• restricciones;<br>• la GRE simulada sigue inmutable;<br>• downgrade y nuevo upgrade. |
| `instalacion_limpia_uat005.py` | Instalador normal de la rama sobre una base vacía nueva:<br>• cabeza `b6c7d8e9f0a1`;<br>• 139 permisos;<br>• columnas y restricciones.<br>La base se borra al terminar. |
| `migrar_dev.py` | Respalda la base de la instancia y la lleva a la cabeza. |
| `sembrar_uat005.py` | Escenarios por la API real:<br>• almacén con y sin establecimiento;<br>• proyecto con una dirección, con varios puntos y sin ubigeo;<br>• conductores, uno con licencia no válida para la GRE;<br>• vehículos, con y sin conductor habitual;<br>• un proveedor de transporte;<br>• productos con y sin peso, en KGM y TNE. |
| `aceptacion_uat005.py` | Aceptación por API, 65 casos:<br>• autocompletado;<br>• matriz por motivo y modalidad (04, 13, 01, 03, 18, M1/L);<br>• origen decidido por el servidor;<br>• ediciones manuales;<br>• peso calculado, alterado, desconocido y confirmado;<br>• idempotencia y cliente de UAT-004;<br>• instantánea inmutable ante cambios del maestro;<br>• permisos y auditoría de los maestros;<br>• flujo completo y rechazo;<br>• red. |
| `guardia_uat005.py` | El guardián de UAT-004, más las rutas nuevas (`autocompletar` y alta en el maestro). Con 6 configuraciones no autorizadas todo falla cerrado. |
| `e2e_uat005.cjs` | Interfaz real en Edge, a 1440 y 375 px:<br>• precarga y origen de cada dato;<br>• motivo 04 frente a 13, transporte privado, público y M1/L;<br>• edición manual con confirmación, resumen y emisión;<br>• visor PDF, peso desconocido y rechazo;<br>• varios destinos, cambio de proyecto y proyecto sin ubigeo;<br>• maestros de producto y proyecto, alta de conductor;<br>• capturas DESPUÉS y auditor de scroll de UAT-003. |
| `e2e_uat004_v5.cjs` | El E2E de UAT-004 completo sobre el formulario nuevo. Solo cambia cómo se llena el formulario. |
| `cliente_http.py` | Cliente HTTP mínimo. Las contraseñas vienen por DPAPI y nunca se imprimen. |

## Orden

```bash
python herramientas/migracion_historica_uat005.py                                   # TOTAL 13 PASS 13
python herramientas/instalacion_limpia_uat005.py                                    # TOTAL 8 PASS 8
python herramientas/restaurar_sembrada.py && python herramientas/aceptacion_uat005.py   # TOTAL 65 PASS 65
python herramientas/guardia_uat005.py                                               # TOTAL 10 PASS 10
python herramientas/restaurar_sembrada.py && python herramientas/correr_e2e.py herramientas/e2e_uat005.cjs <salida>       # TOTAL 52 PASS 52
python herramientas/restaurar_sembrada.py && python herramientas/correr_e2e.py herramientas/e2e_uat004_v5.cjs <salida>    # TOTAL 39 PASS 39
```
