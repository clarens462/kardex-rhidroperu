# Primera consolidación recuperada — 2026-11-05

Instancia sintética navegable: **http://127.0.0.1:5210**. Usuario `admin.v10`;
clave mediante `D:/KardexV10Local/copiar-clave-v10.ps1`. Continúa en modo GRE
externa de ensayo. `DESPACHO_REAL_AUTORIZADO=False`; no se contactó SUNAT.

## Estado recuperado y alcance

- Principal: `master`, `057678f`; 174 modificados y 434 sin seguimiento al inicio.
  Sus cambios de producto se conservaron. No se hizo checkout, reset, clean,
  push ni merge. DEMO 5195, piloto, QA y base principal no se modificaron.
- Worktree: `D:/KardexIntegracionV10`, `work/v10-consolidacion`, inicialmente
  limpio en `5da3128`. Se conservaron todos los commits de Claude.
- Handoff anterior no reflejaba el script de instalaciones limpias ni sus
  resultados externos. Se recuperaron sin rehacer backend ni instalador.
- Commit técnico: `7250b8d`. Commit visual: `feat: unify V10 HYBRID V2 shell and
  inventory screens`; obtener su hash con `git log -2 --oneline`.

## Track A

Dos instalaciones independientes desde PostgreSQL vacío, configuraciones
`CLIENTE_A_LIMPIO` y `CLIENTE_B_LIMPIO`, RUC/almacenes/administradores diferentes.
Ambas alcanzan `b4c5d6e7f8a9`: 88 tablas, 139 permisos, seis roles, esquemas
idénticos; cero filas de negocio iniciales, cero stock y cero rastros ajenos.
Recibos conservan dos system_identifier diferentes.

**402 PASS, 0 FAIL, 0 ERROR, 0 SKIP**, en el conjunto explícito aplicable:

| Suite | PASS |
|---|---:|
| Operación A/B: catálogos, compras, requerimientos, órdenes, recepción, FIFO, anulación, inventario | 77 + 78 |
| GRE sintética A/B | 28 + 28 |
| HSE A/B | 12 + 17 |
| Cola inicial A/B | 5 + 5 |
| Worker/CDR simulada, credenciales y corrupción | 18 |
| Fecha operativa | 11 |
| Cruce entre instalaciones | 10 |
| Backup/restauración A/B | 6 + 6 |
| Áreas, GRE externa en ensayo, otros | 29 + 56 + 8 |
| Reposición HSE: contrato existente | 8 |

`evidence/v10_consolidacion/CLEAN_CONSOLIDATED.json` identifica cada suite y
la repetición corregida del ejecutor de fecha. El intento original con tres
ERROR se conserva; no se borró ni se renombró como PASS. El worker parcial de
Claude fallaba por RUC de fixture histórico; se corrigió el adaptador, no el
producto ni sus aserciones. Ambos clústeres se detuvieron, comprobaron y
eliminaron; puertos 55481/55482 cerrados. No queda base temporal para revisión.

Las 14 fallas históricas y 70 omisiones de otro entorno se clasifican en
[HISTORICAL_FAILURES.md](evidence/v10_consolidacion/HISTORICAL_FAILURES.md).
No se declara PASS de toda la suite histórica. La compatibilidad de migración
antigua sigue separada: backend, instalador, migraciones y deploy son idénticos
a `5da3128`; evidencia previa de migración/piloto reutilizada, sin repetirla.

## Track B

Se reutilizó HYBRID V2, `KxShell` y la política de filtrado de `AppShell`, sin
duplicar decisiones de rol, permisos o módulos. Sidebar global contraíble,
cinco grupos móviles, Source Sans 3, tinta/petróleo, identidad privada del
tenant y logo de sesión. Compras conserva sus rutas y `?seccion=`.

Stock y Movimientos reutilizan `ErpDataTable`, con paginación del servidor;
filas móviles etiquetadas y controles existentes. Stock conserva edición del
mínimo y valorización; sustituye tarjetas decorativas por resumen compacto.
Productos conserva altas/importación/unidades y usa tabla con detalle lateral
de consulta, fotografía, Escape y restitución de foco. Entregas conserva código,
flujo GRE, resumen fijo y bloqueos. No se escribió operación de negocio durante
las comprobaciones visuales.

**60/60** comprobaciones de navegador para las pantallas, seis roles, navegación,
rail, «Más», formularios sin guardar, estados vacíos, error recuperable y foco;
**8/8** adicionales de desplazamiento/navegación global a 1440 y 375. Capturas
reales en `evidence/v10_consolidacion/`, incluidos ambos tamaños y detalle móvil.
Tres controles adicionales confirman que las filas completas caben en móvil.
Revisión de propietario pendiente; no se afirma conformidad completa con lector
de pantalla. El resto de pantallas comparte shell/componentes, sin rediseño
individual de sus disposiciones.

TypeScript, build completo y bundler servido PASS. Lint focalizado: sin errores,
cuatro advertencias de actualización de estado en efectos (tres preexistentes,
una al sincronizar navegación V2). Diff comprobado preservando LF/CRLF originales.

## Contratos, recuperación y límites

Gate V6 oficial del principal: estático y controles negativos PASS. Sigue activo.
Se amplió el sello **candidato** V10.1 para los cambios visuales; invariantes
V9/V10 y controles negativos **43/43 PASS**. No se cambió el validador histórico
ni el gate activo. V10 no se activó en instalación persistente.

Graphify reutiliza el índice principal en este candidato y lo actualiza por AST;
símbolos de shell/panel presentes, cero nodos de fuentes ausentes. Índice local
regenerable y manifiesto se conservan; no se duplicó backend/frontend.

Receta y dependencias locales: `tools/v10_consolidacion/README.md`. Los reportes
y fixtures históricos referenciados permanecen en el repositorio principal.
La receta es reproducible en este workspace Windows, no un paquete portable.
La instancia 5210 se deja encendida para aceptación; los temporales propios se
cerraron. Evidencia propia aproximada: 1 MB; índice: 28 MB; disco libre: 178 GB.
El auditor general `diagnostics_cleanup.py` se ejecutó en modo lectura y se
detuvo tras `REFERENCES_CHECKED` (18.698 documentos), sin plan de borrado ni
eliminación general. La limpieza propia de clústeres sí está completada y
comprobada en los recibos y `LIMPIEZA.json`.
