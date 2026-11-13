# Pre-integración: UAT-010B-UI-02 «Elegir productos»

Estado: **corregido en rama aislada**, sin push ni merge.
- Rama: `fix/pre-integracion-ui02`, sobre `dd8cc0d`, que contiene UAT-001 a UAT-010B y la corrección del proveedor.
- Worktree: `D:/KardexFixUI02`. Su `frontend/node_modules` es una unión a `D:/KardexFixUAT005/frontend/node_modules`, igual que en UAT-010 y UAT-010B; las dependencias son idénticas.
- `740155b` y `dd8cc0d` quedan intactos.

## 1. Causa raíz (medida, no supuesta)

`DlgProductos` (`components/areas/AreasDialogos.tsx`) muestra la lista `.ar-productos`, que tiene `overflow:auto`, dentro de `.ar-dlg .cu`. Ese cuerpo es flex en columna y está limitado por `max-height:calc(100dvh - 32px)`.
- Con `flex-shrink:1` y `overflow` distinto de `visible`, la altura mínima automática de la lista es 0. Cuando el diálogo no cabe, la lista absorbe todo el recorte y el cuerpo no se desplaza.
- Es el mismo mecanismo que UI-01.

| Ventana | Lista antes (visible / contenido) | Cuerpo antes (visible / contenido) |
|---|---|---|
| 844×390, 5/18/42 productos | **101** / 176, 968, 1832 | 218 / 218: no se desplaza |
| 1024×600, 18 o más | 311 / 968: cede 9 px | 428 / 428 |
| 1440×900, 1280×800 y 390×844 | 320 o el contenido completo | Sin recorte |

## 2. Corrección (`pages/MaestrosAreasPage.css`, una regla)

`.ar-productos` pasa a llevar `flex-shrink:0` y `max-height:min(320px,45dvh)`.
- Solo `DlgProductos` usa esta clase. No cambian el componente, el backend, los permisos ni los datos.
- **No se usa `overscroll-behavior:contain`,** a diferencia de UI-01. Así, al llegar al final de la lista, el desplazamiento continúa en el cuerpo del diálogo: en móvil horizontal la lista ocupa casi todo el cuerpo y no debe bloquearlo.

**Resultado:**
- 844×390: lista de 176 px, unas 5 filas en lugar de 3; el cuerpo se desplaza hasta la paginación.
- 1024×600: 270 px, sin recorte.
- Las demás ventanas, sin cambios.

## 3. Pruebas

**Instancia:** `DEV_UI02` (`D:/KardexDevUI02`), 100 % sintética.
- Clúster nuevo con `initdb` en el puerto 55841, con la semilla aprobada de UAT-010B.
- 24 productos sintéticos: listas de 1, 5 y 18 por búsqueda, y 42 en total.
- Catálogo de ALM-GEN restringido.
- API 8171; web 5341 con `dd8cc0d` (antes) y web 5342 con la rama (después).

| Prueba | Antes | Después |
|---|---|---|
| `sonda_ui02.cjs`: 5 ventanas × 4 listas, búsqueda por código, descripción y marca, estado vacío, ratón y teclado, lista larga, foco visible, Escape y errores JS | 47/50 (844×390 con 5, 18 y 42) | **50/50** |
| `sonda_desplazamiento_ui02.cjs`: la rueda recorre la lista y sigue en el cuerpo hasta la paginación (844×390) | PASS (no había nada que desplazar) | **PASS** (cuerpo desplazado 74 de 75 px) |
| Regresión UI-01: `sonda_excepcion.cjs` y `regresion_ui01.cjs` | — | **32/32** y **21/21** |
| `regresion_ui02_api.py`: guardar la lista de productos permitidos, selección restringida, crear/revisar/enviar requerimiento, política de área, proveedor 403 en `/operativos`, `/modulos` y `/stock` y 200 en su portal, 401 sin sesión, inventario y permisos sin cambios | — | **17/17** |
| `e2e_navegacion_ui02.cjs`: Compras, Almacén, maestros, HSE y el portal del proveedor a 1440 y 390 px | — | **34/34** |

**Contrato sucesor:**
- Ensayo en memoria: solo cambia el hash de `MaestrosAreasPage.css`; invariantes PASS y 193/193.
- Tras `sellar`, la validación da código 0: 165 archivos, invariantes V10 PASS, **193/193**, `CANDIDATO`, inactivo.

**Gate V6:** FAIL `OFFICIAL_SUCCESSOR_SOURCE_CHANGED: gre5e/outbox_pg.py`, histórico y sin cambios.

## 4. Pendiente

- Regresión global y suites `pytest` que necesitan su entorno.
- Gate V6 histórico.
- La consolidación con los datos de OWNER se probó con `740155b`. Las dos correcciones posteriores (seguridad en `dd8cc0d` y UI-02) solo se probaron con datos sintéticos.
- Integrar en OWNER requiere autorización expresa.
