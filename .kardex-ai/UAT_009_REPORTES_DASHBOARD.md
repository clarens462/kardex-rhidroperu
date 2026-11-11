# UAT-009 — Módulo Reportes como tablero ejecutivo

Estado: **CANDIDATO en rama de revisión** `feat/uat-009-reportes-dashboard` (sobre `78010fa`, UAT-001..008). No integrado en OWNER_UAT 5230 ni en otras ramas. Sin push ni merge.

Instancia de revisión: `DEV_UAT009_REPORTES`, http://127.0.0.1:5290/almacen/reportes (datos 100 % ficticios). Guía: `D:\KardexDevUAT009\GUIA_UAT009.md`.

## 1. Diagnóstico de la pantalla anterior

- **Sin margen lateral.** La página no usaba el contenedor `erp-page` y quedaba pegada al menú.
- **Indicadores repetidos.** Compras y consumo neto aparecían en las tarjetas y otra vez en «Indicadores de abastecimiento».
- **Tarjetas sin jerarquía.** Seis KPI de igual peso con iconos decorativos. La «variación del consumo» era una tarjeta aparte, sin relación con el valor que compara.
- **Gráfico pobre.** Solo una línea de consumo, sin compras ni leyenda. El detalle por mes estaba en una rejilla de cajas duplicada bajo el gráfico.
- **Rankings descuadrados.** Tres tarjetas de alturas muy distintas, con grandes huecos (productos con 8 filas altas frente a proyectos con 4) y sin participación porcentual.
- **Lectura ejecutiva al final.** Los hallazgos quedaban debajo de todo, después de la tabla de datos.
- **Móvil.** Las etiquetas del gráfico salían del ancho de la pantalla a 375 px (detectado por la prueba de textos cortados).

## 2. Cambio visual

Orden de lectura «resumen gerencial», de lo general a lo particular:

1. **Encabezado** con el título y las acciones de siempre: actualizar, exportar tendencia CSV, exportar reporte CSV (Excel) e imprimir o guardar PDF.
2. **Filtros:**
   - periodos rápidos: este mes, últimos 3 meses, últimos 6 meses, este año;
   - desde, hasta, proyecto, proveedor y almacén en una fila;
   - una línea de contexto con el periodo, el **periodo con el que se compara** y los filtros aplicados.
3. **Seis KPI** (6 en una fila desde 1600 px, 3 × 2 en laptop, 2 columnas en tableta y una en móvil, siempre alineados):
   - **Compras del periodo:** variación frente al periodo anterior y minigráfico mensual.
   - **Consumo neto:** variación, minigráfico, y entregas menos devoluciones.
   - **Tasa de devolución:** variación en puntos porcentuales.
   - **Cobertura por compras:** medidor con la marca del 100 %.
   - **Brecha compras − consumo:** con signo y color.
   - **Movimientos:** variación y valor movido.
4. **Evolución mensual** (2/3 del ancho):
   - barras de compras y línea de consumo neto en el mismo eje en soles, con leyenda y mes parcial rayado y rotulado;
   - detalle de compras, consumo, entregas y devoluciones al pasar el puntero, tocar o recorrer los meses con el teclado.
5. **Lectura ejecutiva** (1/3 del ancho, junto al gráfico): los hallazgos del servidor y la lectura de cobertura.
6. **Rankings** de proyectos, productos y proveedores:
   - tres paneles de igual altura con el pie alineado;
   - barras horizontales, participación porcentual y total del periodo;
   - «el primero concentra X %»;
   - productos: los 5 principales y un botón para ver los 8.
7. **Flujo valorizado del periodo.**
   - Entradas: apertura o stock inicial, compras, devoluciones y ajustes positivos.
   - Salidas: entregas y ajustes negativos.
   - Movimiento neto del periodo.
8. **Datos de la tendencia y distribución:** la tabla accesible de siempre, plegada.

**Estética:**
- tokens de HYBRID V2 (`.kx`) y colores de marca (navy para el consumo, el verde azulado `--pri` para las compras);
- lienzo gris claro con paneles blancos de borde fino y radio 8;
- cifras tabulares;
- sin iconos decorativos.

No cambian la navegación, el menú lateral ni otras pantallas.

## 3. Datos: qué se calcula y qué no

**Cambio de servidor**, único, aditivo y de solo lectura: `GET /api/reportes/inventario` devuelve además `anterior`, con los totales del periodo anterior de igual duración. El servidor ya los calculaba para la variación del consumo, pero no los devolvía.
- No cambian la lógica de stock, FIFO, compras ni entregas, ni los permisos, ni el esquema.
- Un cliente anterior ignora el campo; la página nueva tolera que falte.

**Cálculos de la página.** Solo hace proporciones entre valores del servidor: cobertura, tasa, brecha, participación y variaciones.
- Los meses incompletos no se extrapolan.
- Si el periodo anterior es cero, la variación dice «Sin base de comparación».

**No se agregó:**
- **Filtro por categoría:** el reporte no lo admite en el servidor y habría requerido cambiar las consultas.
- **Stock final valorizado:** el reporte no recibe el saldo valorizado al inicio del periodo, así que se muestra el movimiento neto y se aclara que no es el stock final (que se consulta en Stock). «Stock inicial» sigue siendo la apertura registrada en el periodo, como antes.

## 4. Pruebas

| Suite | Resultado |
|---|---|
| Aceptación por API (`aceptacion_uat009.py`) | 17/17 |
| E2E UAT-009 «después», a 1920, 1440, 1366 y 375 px | 45/45 |
| E2E UAT-009 «antes» (código anterior) | 11/12: textos del gráfico fuera del ancho a 375 px |
| UAT-003 recorrido, 172 pantallas en 4 anchos | 0 hallazgos, 0 errores |
| UAT-001/002/003 interacciones, *headless shell* | 39/43: solo fallan las 4 del visor PDF nativo, que ese navegador no tiene |
| UAT-001/002/003 interacciones, Chromium completo | 42/43: el visor UAT-002 pasa en los 4 anchos |
| Typecheck (`tsc -p tsconfig.app.json`) y control de textos UTF-8 | OK |
| Contrato sucesor candidato (resellado y comprobado en una copia limpia) | ver la sección 6 |

El fallo de la última corrida de interacciones es `WHEEL_ORDENES_1728x900`, en Órdenes de compra, una pantalla que este cambio no toca:
- es intermitente: el desplazamiento suave de ese navegador sigue en curso cuando el test mide;
- con *headless shell* pasa, y en dos repeticiones salió una vez PASS y otra FAIL.

**Capturas** en `D:\KardexDevUAT009\resultados\`:
- `antes\capturas\` y `despues\capturas\` (1920, 1440, 1366 y 375 px, la página completa por tramos);
- en `despues`, además: tooltip, comparativo, estado vacío, tendencia y rankings en móvil.

## 5. Compatibilidad

- **UAT-001 (PDF de la orden de compra) y UAT-002 (visor):** PASS en las interacciones.
- **UAT-003 (scroll y alturas):** PASS en el recorrido completo, y la auditoría de scroll de Reportes pasa en los cuatro anchos.
- **UAT-004 a UAT-008:** el cambio no toca su código: GRE simulada, aprobación, entregas, maestros, contratos e invariantes. El contrato sucesor sigue validando todas sus invariantes.

## 6. Contrato sucesor

Se reselló el contrato candidato `KARDEX_V10_1_ENTREGAS_SUCCESSOR_V1` con los archivos de UAT-009. Sigue inactivo y sin gate. Resultado en el informe de cierre.
