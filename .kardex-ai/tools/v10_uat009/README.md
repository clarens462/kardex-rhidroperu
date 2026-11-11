# V10 — UAT-009: módulo Reportes como tablero ejecutivo

Estas pruebas se ejecutan **solo** en una instancia desechable con datos ficticios, como `DEV_UAT009_REPORTES`:
- carpeta `D:/KardexDevUAT009`;
- PG 55690, API 8111, web 5290.

Nunca se ejecutan en OWNER_UAT 5230, DEV_UAT005 5260, DEV_UAT007 5270, DEV_UAT008 5280, DEMO, piloto, QA ni principal.

## Instalación

Herramientas de instancia: las de `../v10_uat008/` con la identidad nueva y una sola fase. UAT-009 no cambia el esquema, así que la rama se instala directamente con el instalador normal (cabeza `b9d0e1f2a3b4`, 139 permisos).

1. `preparar_uat.py`: clúster, instalación, recibo de ensayo y frontend.
2. `sembrar_uat.py demo`: la semilla de siempre.
3. `sembrar_uat009.py`: histórico ficticio may–nov 2026, todo por la API real:
   - 4 obras y 4 proveedores;
   - 6 productos propios del histórico, para que el FIFO avance en orden sin tocar los lotes de la semilla;
   - 18 compras, 28 entregas y 3 devoluciones.
4. `pg_dump` a `respaldos/sembrada_uat009.dump`. `restaurar_sembrada.py` vuelve a ese estado antes de cada suite.

## Archivos

| Archivo | Resultado |
|---|---|
| `aceptacion_uat009.py` | 17/17 por API:<br>• el campo aditivo `anterior` cuadra con SQL (compras, devoluciones, movimientos, consumo);<br>• los campos previos siguen intactos;<br>• la variación del consumo es coherente con `anterior`;<br>• respeta el filtro de proyecto;<br>• permisos (consulta lee, proveedor y sin sesión no);<br>• leer no escribe nada. |
| `e2e_uat009.cjs` | `MODO=antes`: capturas y auditoría de scroll del código anterior.<br>`MODO=despues`: 45/45 a 1920, 1440, 1366 y 375 px:<br>• seis KPI alineados y comparativo;<br>• gráfico con tooltip por puntero, teclado (Tab y flechas) y toque;<br>• mes parcial;<br>• rankings de igual altura con participación;<br>• flujo valorizado y lectura ejecutiva;<br>• periodos rápidos y filtro de proyecto;<br>• estado vacío y exportación CSV;<br>• sin textos cortados, sin desborde, sin doble scroll y sin peticiones externas. |

## Compatibilidad UAT-001/002/003

Se reutilizan `../v10_layout/recorrido.cjs` e `interacciones.cjs`, solo con un cambio en el arranque: aceptan `CHROMIUM_EXE` porque en este equipo Edge 157 no arranca con playwright-core 1.48. La copia adaptada está en la carpeta de la instancia.

- `recorrido.cjs` con Chromium *headless shell*: 172 pantallas, 0 hallazgos y 0 errores.
- `interacciones.cjs`:
  - con *headless shell*: 39/43. Fallan solo las 4 del visor UAT-002, porque ese navegador no trae visor PDF nativo.
  - con Chromium completo (`--headless=new`, `CHROMIUM_NUEVO=1`): 42/43. El visor UAT-002 pasa en los 4 anchos.
  - El que falla es `WHEEL_ORDENES_1728x900`, intermitente: el desplazamiento suave de ese navegador sigue en curso cuando el test mide. En dos repeticiones salió una vez PASS y una vez FAIL. Con *headless shell* pasa.
  - Es la pantalla de Órdenes de compra, que UAT-009 no toca.
