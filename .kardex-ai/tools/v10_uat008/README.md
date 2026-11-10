# V10 — UAT-008: obras de cliente, establecimientos fiscales y vista previa de la GRE simulada

Estas pruebas se ejecutan **solo** en una instancia desechable con datos ficticios, como `DEV_UAT008_OBRAS_CLIENTE`:
- carpeta `D:/KardexDevUAT008`;
- PG 55680, API 8109, web 5280;
- API temporal de guardia: 8110.

Nunca se ejecutan en OWNER_UAT 5230, DEV_UAT005 5260, DEV_UAT007 5270, DEMO, piloto, QA ni principal.

## Instalación

Herramientas de instancia: las de `../v10_uat007/`, con dos cambios:
- `UAT008_FASE=BASE_UAT007` instala y crea los históricos con un checkout temporal de `4b42ccf` (UAT-007);
- después se migra a la rama de UAT-008.

## Archivos

| Archivo | Resultado |
|---|---|
| `migracion_historica_uat008.py` | 18/18. `b9d0e1f2a3b4` sobre una copia con históricos:<br>• filas idénticas;<br>• ninguna obra se clasifica sola;<br>• restricciones (código solo en lugar propio, clasificación válida, punto no vacío);<br>• downgrade y nuevo upgrade. |
| `instalacion_limpia_uat008.py` | 13/13. Instalador normal:<br>• cabeza `b9d0e1f2a3b4`;<br>• 139 permisos;<br>• columnas y restricciones. |
| `aceptacion_uat008.py` | 40/40 por API:<br>• maestros;<br>• escenarios A–G;<br>• vista previa (no guarda, número previsto, coincide con la emisión);<br>• PDF V2 nuevo y PDF histórico idéntico;<br>• flujo de aprobación y salida;<br>• red. |
| `guardia_uat008.py` | 12/12. El guardián de UAT-004/005/007, más la vista previa: falla cerrada con 409 fuera de la instancia autorizada. |
| `e2e_uat008.cjs` | 25/25 en la interfaz:<br>• maestro de proyectos;<br>• aviso del 04 hacia obra de cliente;<br>• vista previa tipo guía a 1440 y 375 px;<br>• volver a editar y emitir;<br>• visor;<br>• 04 entre propios;<br>• scroll. |
| `muestras_guia_uat008b.py` | Tres vistas previas por API (obra de cliente con 13 en transporte privado y público, 04 entre propios) y su PDF V2, para comparar el diseño antes y después. No guarda guías; al terminar se restaura la sembrada. |
| `regresion_*` | UAT-005 API 65/65, UAT-007 API 63/63, UAT-004 E2E 39/39 y UAT-005 E2E 52/52. UAT-007 E2E 37/37 sin cambios. |

## Ajustes de las regresiones

Solo se ajustaron por diseño:
- Los históricos se crearon con UAT-007 y ya tienen columnas de política: se compara la fila completa.
- El código de establecimiento de un proyecto se pide después de elegir «Establecimiento fiscal propio».
- La validación del servidor aparece al «Revisar resumen» (vista previa) y no recién al emitir.
