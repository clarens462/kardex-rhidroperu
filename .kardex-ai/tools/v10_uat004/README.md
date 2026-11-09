# V10 — UAT-004: pruebas de la GRE simulada

Se ejecutan **solo** en una instancia desechable con datos ficticios, como `DEV_UAT004_GRE_SIMULADA` (`D:/KardexDevUAT004`, PG 55650, API 8095, web 5250). Nunca en OWNER_UAT, DEMO, piloto, QA ni principal.

Los scripts de Python importan `uat.py`, el ayudante de la instancia, que identifica el clúster por su recibo y descifra las contraseñas con DPAPI. Hay que copiarlos a la carpeta `herramientas/` de la instancia y ejecutarlos desde allí.

| Archivo | Qué comprueba |
|---|---|
| `aceptacion_uat004.py` | Aceptación por API, 77 casos:<br>• capacidad y permisos;<br>• catálogo oficial (08/09/19 bloqueados) y validaciones del traslado;<br>• numeración ficticia e idempotencia;<br>• PDF íntegro, determinista y sin `Content-Disposition` salvo descarga (UAT-001);<br>• error técnico y reintento sin duplicar;<br>• aceptación y rechazo simulados;<br>• aprobación de ensayo (administrador distinto de quien emitió, que no ejecuta);<br>• correspondencia de materiales;<br>• concurrencia (5 solicitudes, una sola salida);<br>• FIFO en dos lotes, anulación y GRE no reutilizable;<br>• auditoría;<br>• inmutabilidad en BD;<br>• integridad del Kardex. |
| `guardia_uat004.py` | Levanta una API temporal en 8096 con configuraciones no autorizadas y exige que todo falle cerrado, sin stock ni registros y con auditoría:<br>• solo variables, sin recibo;<br>• recibo antiguo sin alcance;<br>• alcance alterado;<br>• otra instancia;<br>• sin modo de ensayo;<br>• clon de la base.<br>El clon se elimina al terminar. |
| `e2e_uat004.cjs` | Interfaz real en Edge, a 1440 y 375 px:<br>• flujo completo con dos usuarios, visor UAT-002 y descarga idéntica;<br>• error, reintento, aprobación, salida, historial y anulación;<br>• rechazo, permisos y recarga;<br>• auditor de scroll UAT-003 en cada etapa;<br>• peticiones externas desde el navegador. |
| `migracion_historica_uat004.py` | Migración `b5c6d7e8f9a0` sobre una copia con históricos de otra instancia desechable, en `a0b1c2d3e4f5`:<br>• upgrade sin cambiar filas existentes;<br>• columna nula, dueño y triggers;<br>• downgrade antes de usar y nuevo upgrade.<br>La copia se borra. |
| `lanzar_api_auditada.py` | Lanza la API con un *audit hook* de Python que registra cada `socket.connect` y resolución DNS en `logs/red_api.jsonl`. Es la evidencia de cero contactos externos. |
| `restaurar_sembrada.py` | Devuelve la base de la instancia al estado sembrado para repetir pruebas. |
| `correr_e2e.py`, `copiar_clave.py` | Pasan las contraseñas ficticias por entorno o portapapeles; nunca las imprimen. |

## Orden

```bash
python herramientas/sembrar_uat.py demo        # ver la instancia DEV_UAT002/OWNER_UAT para preparar_uat.py y sembrar_uat.py
python herramientas/restaurar_sembrada.py && python herramientas/aceptacion_uat004.py   # TOTAL 77 PASS 77 esperado
python herramientas/guardia_uat004.py                                                   # TOTAL 10 PASS 10 esperado
python herramientas/migracion_historica_uat004.py                                       # TOTAL 11 PASS 11 esperado
python herramientas/restaurar_sembrada.py && python herramientas/correr_e2e.py herramientas/e2e_uat004.cjs <salida>   # TOTAL 39 PASS 39 esperado
```

El navegador de este equipo tiene inyección web del antivirus: Kaspersky agrega un script a cada página. La E2E informa esas peticiones aparte y falla ante cualquier otro destino externo y ante cualquier dominio SUNAT.
