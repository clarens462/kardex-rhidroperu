# Pre-integración: espaciado entre el menú lateral y el contenido

Estado: **corregido en rama aislada**, sin push ni merge. Pendiente de la revisión visual del propietario.
- Rama: `fix/pre-integracion-layout-consistency`, sobre `cbfcbbb` (UAT-001 a UAT-010B, UI-01, seguridad del proveedor y UI-02).
- Worktree: `D:/KardexFixLayout`. `frontend/node_modules` es una unión a `D:/KardexFixUAT005/frontend/node_modules`, como en las ramas anteriores.
- Commit de la corrección: `13a9958`. `cbfcbbb` y las ramas anteriores quedan intactas.

## 1. Causa raíz (medida, no supuesta)

`KxShell` monta las páginas dentro de `.kx-main`, que no tiene margen interior por diseño. Cada página lo aporta con `.erp-page` (20 px; 16 px a ≤768 px) o con su variante `.kx-page`.
- Seis raíces de página se montan sin ese contenedor: `.page-stack` (Inicio y la página provisional), `.compras-page`, `.documentos-page`, `.auditoria-page`, `.cfg-entregas` y `.tenant-profile`.
- Por eso su título y su contenido empezaban justo en el borde del menú. Medido con la cadena de `padding` del `h1`: 0 px en toda la cadena.
- `.cfg-entregas` y `.tenant-profile` están centradas con `max-width`. Se ven bien a 1440 px, pero tocan el menú a ≤1024 px (Perfil, a ≤1280 px).
- No es un problema de `margin-left`: el menú (216 px; 56 px contraído) y `.kx-main` ya empiezan en la misma coordenada. Faltaba el margen interior.

## 2. Corrección (`styles/kardex-v2-erp.css`, junto a `.erp-page`)

```css
.kx .kx-main > :is(.page-stack,.compras-page,.documentos-page,.auditoria-page,.cfg-entregas,.tenant-profile) { padding:20px; }
.kx .kx-main > .compras-page .erp-page { padding:0; }
.kx .kx-main > .compras-page.compras-registro { padding-bottom:0; }
/* en @media(max-width:768px), junto a .erp-page: */ … { padding:16px; }
```

- Reutiliza los mismos valores de `.erp-page`, pero no su clase. Así no hereda la transformación de tablas a tarjetas en móvil ni el estilo de los controles.
- Usa el combinador hijo: no alcanza a usos anidados.
- Sin `!important`, sin transformaciones y sin cambiar el ancho del menú.
- Hay dos variantes explícitas:
  - Requerimientos ya trae su `.erp-page` dentro de Compras, así que no duplica el margen.
  - Nueva compra no añade margen inferior, porque su barra fija de resumen ya cierra la página. Con ese margen, el auditor de UAT-003 detectaba 174 px de espacio vacío a 375×812, frente a 158 px antes; ahora vuelve a 0 hallazgos.
- Sin cambios de TSX, backend, rutas, permisos, migraciones ni datos. El árbol `backend/` es idéntico a `cbfcbbb`.

## 3. Pruebas (instancia `DEV_LAYOUT`, ver `tools/v10_layout_fix/README.md`)

**Geometría (`sonda_layout.cjs`):** 40 pantallas × 8 ventanas (1920×1080, 1440×900, 1280×800, 1024×768, 1024×600, 844×390, 390×844 y 375×667).

| | Antes (`cbfcbbb`) | Después |
|---|---|---|
| Total | 246/320 | **320/320** |
| Inicio, Compras (5 pestañas), Documentos y Auditoría | Título a 0 px | **20 px**; **16 px** en móvil |
| Configuración de entregas y Perfil empresarial | 0 px a ≤1024 px | **20 px**; **16 px** en móvil; centradas en ventanas anchas |
| Las otras 30 pantallas | — | Sin ningún cambio de coordenada |
| Barra fija de Nueva compra | — | De x = 236 hasta el ancho útil − 20; dentro en las 8 ventanas |

Otros valores medidos:
- Menú: 216 px en todas las ventanas de escritorio y 56 px contraído.
- Sin desborde horizontal del documento ni de `.kx-main`.

**Regresión y funcionales (sobre el contenido final):**

| Prueba | Resultado |
|---|---|
| UI-02 `sonda_ui02.cjs` | **50/50** |
| UI-02 desplazamiento | **PASS** (cuerpo 74 de 75 px, igual que en su certificación) |
| UI-01 `sonda_excepcion.cjs` | **32/32** |
| UI-01 `regresion_ui01.cjs` | **21/21** |
| E2E de navegación: admin, almacén y proveedor a 1440 y 390 px | **34/34** |
| UAT-003 `recorrido.cjs` | **172 pantallas, 0 hallazgos**, 0 errores |
| UAT-003 `interacciones.cjs` | **43/43** |
| `funcional_layout.cjs` | **10/11** |

Detalle de `funcional_layout.cjs`:
- Pasan: menú contraído y expandido, enlace de salto y foco visible, las 5 pestañas, barra fija, filtros de Documentos y Auditoría, portal del proveedor sin módulos internos y menú «Más» en móvil.
- La prueba 11 falla igual en `cbfcbbb`, así que es **preexistente** (ver la sección 5).

**Contrato sucesor:** `sellar`: solo cambia el hash de `kardex-v2-erp.css` (`4d684a06…`). `validar --negative-controls`: código 0, 165 archivos, invariantes V10 PASS, **193/193**, `CANDIDATO`, inactivo. No se tocó ningún invariante.

## 4. Revisión visual

Instancia `DEV_LAYOUT`: http://127.0.0.1:5352 (después) y http://127.0.0.1:5351 (antes). Datos sintéticos.

## 5. Hallazgos preexistentes (sin corregir: fuera de alcance)

- **«Nuevo requerimiento»:** el foco no llega al título del formulario. El `requestAnimationFrame` se ejecuta antes de que exista la tarjeta. Idéntico en `cbfcbbb`.
- **Tras un cambio de ruta,** el shell enfoca `#main-content`. Por eso el primer Tab va a la barra superior y no al enlace de salto, que sigue disponible y funciona. Este comportamiento no cambia.
