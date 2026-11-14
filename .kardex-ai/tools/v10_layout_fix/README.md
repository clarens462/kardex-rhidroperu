# V10 — Corrección de espaciado entre el menú y el contenido

Instancia **desechable y 100 % sintética** `DEV_LAYOUT` (`D:/KardexDevLayout`):
- PG 55851, API 8181 (backend de la rama, idéntico a `cbfcbbb`);
- web 5351 con el frontend de `cbfcbbb` (antes) y web 5352 con el de la rama (después).

Nunca se usa contra OWNER_UAT 5230, DEV_UI02 5341/5342, DEMO, piloto, QA ni principal. Contraseñas solo en DPAPI; nunca se imprimen.

| Archivo | Qué hace |
|---|---|
| `uat.py` | Identidad, puertos y utilidades de la instancia (copia adaptada de DEV_UI02) |
| `preparar_layout.py` | `initdb` nuevo, semilla aprobada `migrada_uat010b.dump`, contraseñas nuevas, compila y sirve el «antes» |
| `construir_despues.py` | Compila y sirve el «después» (5352) |
| `control_layout.py` | `iniciar`, `detener` o `estado` de SOLO esta instancia |
| `restaurar_layout.py` | Devuelve `kx_layout` a la semilla tras pruebas destructivas |
| `fixture_ui02.py` | Fixture temporal de UI-02 (24 productos `UI02-*`) para repetir sus sondas |
| `correr.py` | Ejecuta un script de Playwright con las claves por entorno |
| `sonda_layout.cjs` | Geometría real por página y ventana: borde del menú, inicio de `.kx-main`, margen izquierdo y derecho efectivo, alineación título/tarjeta, desbordes, barras sticky y controles recortados |
| `funcional_layout.cjs` | Menú contraído/expandido, teclado (salto y foco), pestañas de Compras, «Nuevo requerimiento», filtros de Documentos y Auditoría, barra fija, portal del proveedor y menú «Más» |
| `cadena.cjs`, `culpable.cjs` | Diagnóstico: cadena de padding del `h1` y elementos que exceden el ancho útil |

Las sondas certificadas de UI-01, UI-02, la navegación E2E y las herramientas de UAT-003 (`v10_layout/recorrido.cjs`, `interacciones.cjs`) se ejecutan sin cambios desde copias en la carpeta de la instancia. Única adaptación de esas copias: lanzan el Chromium empaquetado (`CHROMIUM_EXE`) porque Edge no arranca sin interfaz en este equipo.

## Orden

1. `preparar_layout.py` (con el worktree limpio en `cbfcbbb`) y `construir_despues.py`.
2. `correr.py sonda_layout.cjs <salida> BASE=… ETIQUETA=antes|despues VENTANAS=…`.
3. `restaurar_layout.py`, `fixture_ui02.py`, sondas de UI-01/UI-02, E2E, `funcional_layout.cjs`, `recorrido.cjs`, `interacciones.cjs`; después `restaurar_layout.py`.
