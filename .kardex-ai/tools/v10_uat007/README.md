# V10 — UAT-007: aprobación interna configurable por empresa

Estas pruebas se ejecutan **solo** en una instancia desechable con datos ficticios, como `DEV_UAT007_APROBACION_CONFIGURABLE`:
- carpeta `D:/KardexDevUAT007`;
- PG 55670, API 8107, web 5270;
- API temporal de guardia: 8108.

Nunca se ejecutan en OWNER_UAT 5230, DEV_UAT005 5260, DEMO, piloto, QA ni principal.

## Herramientas reutilizadas

Se reutilizan las herramientas de instancia de UAT-004/005: `preparar_uat.py`, `sembrar_uat.py`, `sembrar_uat005.py`, `restaurar_sembrada.py`, `migrar_dev.py`, `control_dev.py`, `correr_e2e.py`, `lanzar_api_auditada.py` y `cliente_http.py`, de `../v10_uat004/` y `../v10_uat005/`.

`uat.py` se copia aquí porque cambia en dos puntos:
- **Dos fases.** Con `UAT007_FASE=BASE_UAT005`, un checkout temporal de `dc6c383` instala la base e históricos con el código de UAT-005. Sin la variable, se usa la rama de UAT-007.
- **Arranque de PostgreSQL.** `pg_ctl` se lanza directo, sin PowerShell, porque en este equipo PowerShell tardaba más de 60 s.

## Archivos

| Archivo | Qué comprueba |
|---|---|
| `preparar_continuar.py` | Sigue `preparar_uat.py` después de `initdb` si el arranque expiró. No crea otro clúster. |
| `historico_uat007.py` | Con el código de UAT-005, crea GRE simuladas en todas las etapas (H1..H5) y guarda sus huellas y el PDF. |
| `migracion_historica_uat007.py` | Migración `b8c9d0e1f2a3` sobre una copia con históricos (29 casos):<br>• filas idénticas;<br>• instantáneas nulas;<br>• sin política inventada ni permisos nuevos;<br>• restricciones y disparadores (solo agregar, orden de versión, política anterior, organización cruzada, instantáneas inmutables);<br>• downgrade y nuevo upgrade. |
| `instalacion_limpia_uat007.py` | Instalador normal sobre una base vacía (12 casos):<br>• cabeza `b8c9d0e1f2a3`;<br>• 139 permisos;<br>• tabla de políticas vacía;<br>• dueño `kardex_app`. |
| `aceptacion_uat007.py` | API, 63 casos:<br>• históricos;<br>• configuración (lectura y escritura solo ADMIN con autoridad, validación, idempotencia, concurrencia, auditoría);<br>• modo A con separación de funciones;<br>• modo B con todos los controles;<br>• pendientes no aprobadas por un cambio;<br>• la más estricta al volver a obligatoria;<br>• mensajes de etapa (UAT-006);<br>• stock y FIFO una vez;<br>• red. |
| `guardia_uat007.py` | El guardián de UAT-004/005 con 6 configuraciones no autorizadas, más la política:<br>• el modo B no se registra fuera de la instancia autorizada (409 auditado);<br>• una fila B registrada no tiene efecto con un recibo alterado. |
| `e2e_uat007.cjs` | Interfaz real a 1440 y 375 px:<br>• Configuración de entregas (teclado, confirmación, Esc, historial);<br>• modo A (aviso rojo corregido, aprobación, salida);<br>• modo B;<br>• rechazo;<br>• visor PDF;<br>• acceso denegado;<br>• auditor de scroll de UAT-003. |

## Orden

```bash
UAT007_FASE=BASE_UAT005 python preparar_uat.py      # base e instalador de UAT-005 (o preparar_continuar.py)
UAT007_FASE=BASE_UAT005 python sembrar_uat.py demo && UAT007_FASE=BASE_UAT005 python sembrar_uat005.py
UAT007_FASE=BASE_UAT005 python historico_uat007.py
python migracion_historica_uat007.py                 # TOTAL 29 PASS 29
python instalacion_limpia_uat007.py                  # TOTAL 12 PASS 12
python migrar_dev.py                                 # respaldo pre_uat007.dump y upgrade
pg_dump -> respaldos/sembrada_uat007.dump            # estado sembrado y migrado para restaurar
python restaurar_sembrada.py && python guardia_uat007.py      # TOTAL 12 PASS 12
python restaurar_sembrada.py && python aceptacion_uat007.py   # TOTAL 63 PASS 63
python restaurar_sembrada.py && python correr_e2e.py e2e_uat007.cjs <salida> CHROMIUM_EXE=<chrome-headless-shell.exe>
```

Navegador: Edge 157 se cierra al iniciar con playwright-core 1.48 en modo headless antiguo. Se usa el Chromium headless shell ya instalado (`ms-playwright/chromium_headless_shell-1248`). Ese navegador no trae visor PDF nativo, así que el visor de UAT-002 muestra su alternativa diseñada; el PDF se verifica por bytes.

## Regresiones de UAT-004/005 adaptadas

Son copias de las de UAT-004/005 con prefijo `regresion_`. Solo cambian en cinco cosas:
- **Navegador.** Usan `CHROMIUM_EXE`.
- **Visor PDF.** Aceptan la alternativa de UAT-002 cuando el navegador no tiene visor PDF nativo.
- **Textos de UAT-006/007**, que cambian a propósito:
  - «Aprobada internamente por X», antes «Aprobó X»;
  - la etapa «GRE rechazada en simulación» o «pendiente de respuesta simulada», en lugar del mensaje genérico.
- **Recuento inicial de GRE.** Se compara con el inicio, porque la semilla trae históricos.
- **Histórico de UAT-004.** Se comprueba sobre H1, el histórico de esta instancia.
