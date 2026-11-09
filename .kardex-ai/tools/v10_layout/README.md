# V10 — Regresión de scroll y alturas (UAT-003)

Pruebas en Edge real contra una instancia **desechable** con datos ficticios (por ejemplo DEV_UAT002_VISOR, 5240/5241). Nunca contra OWNER_UAT, DEMO, piloto, QA ni principal.

| Archivo | Qué comprueba |
|---|---|
| `auditor_scroll.js` | Se ejecuta en la página. Detecta: regiones verticales anidadas o paralelas sin justificar (incluido «documento + `.kx-main`»), barras `overflow:scroll` siempre visibles, scroll horizontal global, controles recortados o fuera del viewport, elementos que desbordan el viewport, espacio vacío excesivo bajo el contenido y alturas forzadas a la del viewport. |
| `recorrido.cjs` | Recorre todas las pantallas V10 (admin, almacén, HSE y portal de proveedores) en 1728×900, 1440×900, 1366×768 y 375×812, más el detalle de una orden de compra. Escribe `auditoria.json` y capturas. |
| `interacciones.cjs` | Rueda, touchpad, eventos táctiles, teclado (enlace de salto, PageDown/End, último control visible), formulario largo, listado largo, tabla ancha (scroll local con teclado), modales (cuerpo desplazable, fondo quieto, `body` restaurado, foco y posición conservados), diálogo de tarea, cambio de ruta y vuelta atrás, visor UAT-002 (PDF, descarga, cierre) y cabeceras UAT-001. |

El auditor no cuenta como fallo las regiones internas legítimas:
- diálogos abiertos;
- la navegación lateral;
- `textarea`/`select` y popups de combobox;
- tablas con scroll horizontal dentro de una región;
- **regiones accesibles y acotadas** (`role=region` con nombre, `tabindex=0` y `max-height`), que se listan aparte en `regionesJustificadas`.

Cuando hay un diálogo modal abierto, tampoco evalúa los controles del fondo, porque son inertes por diseño.

## Uso

Requisitos: Edge instalado y `playwright-core` en una carpeta temporal (`npm i playwright-core@1.48.2`). Las contraseñas de los usuarios ficticios se pasan por entorno y nunca se imprimen.

```bash
export PWC=<ruta>/node_modules/playwright-core BASE=http://127.0.0.1:5241 OUT=<carpeta de salida>
export PW_ADMIN=… PW_ALMACEN=… PW_HSE=… PW_PROVEEDOR=…   # usuarios *.uat de la instancia desechable
node recorrido.cjs        # PANTALLAS n CON_HALLAZGOS 0 ERRORES 0 esperado
node interacciones.cjs    # TOTAL n PASS n FAIL 0 esperado (SOLO_W=1440,375 limita los viewports)
```

`interacciones.cjs` no modifica datos. Solo abre, desplaza, cierra y descarga el PDF de la orden 1.
