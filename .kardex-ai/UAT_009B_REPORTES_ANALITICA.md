# UAT-009B — Segunda iteración del tablero de Reportes

Estado: **CANDIDATO en rama de revisión** `feat/uat-009b-reportes-analitica`, worktree `D:/KardexFixUAT009B`.
- Base: `342c925`, la rama de UAT-009 con UAT-001..009.
- Sin commit, push ni merge.
- No integrado en OWNER_UAT 5230, que no se tocó.

Instancia de revisión: `DEV_UAT009B_REPORTES`, http://127.0.0.1:5291/almacen/reportes, con datos 100 % ficticios.
- Guía: `D:\KardexDevUAT009B\GUIA_UAT009B.md`.
- La iteración 1 sigue en 5290 para comparar.

## 1. Cambios visuales

| Antes (UAT-009) | Ahora (UAT-009B) |
|---|---|
| Seis KPI del mismo peso | Compras y consumo neto destacan: cifra mayor, fondo teñido y columnas más anchas desde 1600 px |
| Lectura ejecutiva: cajas grises con icono | Titular de cobertura (verde o ámbar), hasta 4 hallazgos numerados con separadores finos y «Ver N más». Hallazgos nuevos: concentración del 80 % y producto más devuelto |
| Un mes solo: una barra suelta en un gráfico vacío | «Periodo frente al anterior»: aviso contextual, barras actual frente a anterior con su variación, y botones para ver 3 o 6 meses |
| Rankings con % pequeño y «el primero concentra» | % del total en una píldora por fila; el pie dice cuánto concentran los 3 primeros |
| «Productos de mayor impacto» | **«Productos por consumo valorizado»**, con vistas Mayor y Menor |
| «Flujo valorizado»: barra apilada de 6 colores | «Movimientos por tipo» (ver la sección 2) |
| Rejilla discontinua | Rejilla sólida y tenue |
| Bloques sin título | Títulos de sección: Rankings, Concentración (Pareto), Devoluciones y movimientos |

**Por qué se reemplazó el flujo valorizado.** Su barra apilada de seis colores no supera la validación de paleta para daltonismo y contraste:
- seis tonos que no se distinguen bien entre sí;
- cuatro con contraste menor que 3:1.

Por eso los tipos se codifican ahora por sentido: entrada en verde azulado y salida en navy, con el nombre y el conteo escritos en cada fila.

## 2. Gráficos nuevos

1. **Proyectos con menor consumo:** vista «Menor» del ranking de proyectos.
   - Solo entran los proyectos con entregas en el periodo.
   - El orden es ascendente por consumo neto.
2. **Productos con menor consumo:** vista «Menor» del ranking de productos, solo con productos entregados en el periodo.
3. **Pareto de consumo por producto** y **Pareto de compras por proveedor**:
   - un solo eje en %: las barras son la participación y la línea es el acumulado;
   - referencia del 80 %;
   - el «núcleo» que forma el 80 % va en color pleno y el resto atenuado;
   - más de 10 elementos se agrupan en «Resto».
   - No usa doble eje: es deliberado.
4. **Devoluciones:** por proyecto o por producto. Cada fila muestra el valor devuelto, el % sobre el total devuelto y el % sobre lo entregado.
5. **Movimientos por tipo:**
   - compras, entregas, devoluciones, ajustes positivos y ajustes negativos, más la apertura si existe;
   - cada uno con su número de movimientos y su valor;
   - resumen de entradas, salidas y neto, con la aclaración de que el neto no es el stock final.

Cada gráfico se puede leer con el puntero, al tacto y con el teclado. También está en tabla dentro de «Ver datos de los gráficos». La exportación CSV incluye las listas completas.

## 3. Validación funcional: qué salió solo del frontend y qué no

| Gráfico | ¿Con el payload anterior? | Motivo exacto |
|---|---|---|
| Movimientos por tipo, valor | **Sí** | `kpis` ya trae compras, entregas, devoluciones, ajustes positivos, ajustes negativos y apertura |
| Movimientos por tipo, conteo | **Parcial** | `distribucion` agrupa `AJUSTES`: no hay conteo separado de ajustes positivos y negativos |
| Pareto de productos | **Parcial** | `top_productos` trae solo 8 filas (`LIMIT 8`). El resto puede agruparse como «Resto» con `consumo_neto`, pero no se sabe cuántos productos forman el 80 % |
| Pareto de proveedores | **Parcial** | `top_proveedores` trae solo 5 filas (`LIMIT 5`) |
| Proyectos con menor consumo | **No** | `top_proyectos` va ordenado de mayor a menor, `LIMIT 5`, y excluye consumo ≤ 0 |
| Productos con menor consumo | **No** | Mismo motivo: `LIMIT 8`, de mayor a menor |
| Devoluciones por proyecto o producto | **No** | El payload no trae devoluciones desagregadas |

**Cambio mínimo de servidor aplicado**, aditivo y de solo lectura:
- `GET /api/reportes/inventario` devuelve además `analitica`, con:
  - `proyectos`: entregas, devoluciones y consumo neto por proyecto con actividad;
  - `productos`: lo mismo por producto, más la cantidad neta y la devuelta;
  - `proveedores`;
  - `movimientos_tipo`: conteo y valor por tipo crudo, con los ajustes separados;
  - `limite` (500) y `truncado`.
- Misma ruta, mismo permiso (`inventario.ver`) y mismos filtros: estado `CONFIRMADO`, periodo, proyecto, proveedor y almacén.
- No cambian el esquema, las migraciones, la lógica de stock, el FIFO ni los campos existentes.
- Son 4 consultas `GROUP BY` sobre las mismas tablas que ya usa el reporte.

**Si el servidor no envía `analitica`** (por ejemplo, un servidor anterior), la página sigue funcionando y lo indica:
- Pareto parcial con «Resto» y una nota;
- vista «Menor» deshabilitada, con explicación;
- devoluciones sin detalle;
- conteo de ajustes «junto a los otros ajustes».

**Si prefieres no tocar el backend**, quedan en solo frontend:
- movimientos por tipo, por valor;
- los dos Pareto parciales.

Sin backend no se pueden hacer los rankings de menor consumo ni las devoluciones desagregadas.

## 4. Pruebas

| Suite | Resultado |
|---|---|
| Aceptación API nueva, `aceptacion_uat009b.py` | **54/54**. Cada lista cuadra con los KPI del mismo reporte y con SQL, en todo el rango, en noviembre, y con filtros de proyecto, proveedor y almacén. También cubre periodo vacío, fechas invertidas, permisos (consulta lee, proveedor no, sin sesión 401) y que leer no escribe (movimientos, auditoría y lotes) |
| Aceptación API de UAT-009, regresión con la semilla ampliada | **17/17** |
| E2E navegador, `e2e_uat009b.cjs`, a 1920, 1440, 1366 y 375 px | **70/70**. KPI y paneles alineados por fila; vistas Mayor y Menor; Pareto con puntero, teclado y tacto; devoluciones; movimientos con ajustes; un solo mes; filtros; vacío; CSV; sin textos cortados, sin desborde, sin doble scroll, sin errores JS y sin red externa |
| Recorrido de scroll UAT-003, `compat_uat003_recorrido.cjs` | **172 pantallas, 0 hallazgos, 0 errores** |
| `tsc -p tsconfig.app.json`, `py_compile` y control UTF-8 | OK |
| Contrato sucesor candidato, resellado | 150 archivos, invariantes V10 PASS, controles propios **151/151**. Sigue `CANDIDATO`, inactivo y sin gate |
| Gate V6 `--static-only --negative-controls` | FAIL `OFFICIAL_SUCCESSOR_SOURCE_CHANGED: gre5e/outbox_pg.py`. Es **idéntico en la base 342c925**, por diseño en las ramas V10; este cambio no toca ese archivo |

Corregido durante las pruebas: en el comparativo de un solo mes, un consumo neto negativo (más devuelto que entregado) dibujaba la barra a ancho completo. Ahora no dibuja barra.

Corregido al revisar antes del commit: el E2E comprobaba el panel «Periodo frente al anterior» antes de que se volviera a pintar tras pulsar «Este mes». Era una carrera de la prueba, no del producto: la captura posterior ya mostraba el panel correcto. Ahora la prueba espera a que aparezca el panel. Repetido: **70/70**, API **54/54**, regresión UAT-009 **17/17** y contrato **151/151**.

## 5. Archivos

- Backend:
  - `backend/app/api/reportes.py`: `_obtener_analitica` y el campo `analitica`.
  - `backend/app/schemas/reporte.py`: los cuatro modelos nuevos.
- Frontend:
  - `frontend/src/types/reporte.ts`;
  - `frontend/src/pages/ReportesPage.tsx` y `.css`;
  - nuevo: `frontend/src/components/reportes/ParetoReporte.tsx`.
- Contrato: `.kardex-ai/tools/kardex_v10_1_successor_v1.json`, resellado.
- Herramientas: `.kardex-ai/tools/v10_uat009b/`, con la semilla complementaria, la aceptación por API y el E2E.

## 6. Evidencia

En `D:\KardexDevUAT009B\resultados\`:
- `API_ACEPTACION_UAT009B.json` y `API_ACEPTACION_UAT009.json`;
- `e2e\E2E_UAT009B.json` y `e2e\capturas\`: la página por tramos en los 4 anchos y los paneles nuevos;
- `compat_recorrido\auditoria.json`.

Las capturas del recorrido se borraron: son regenerables.
