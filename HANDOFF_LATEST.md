# V10 consolidación recuperada — 2026-11-05

Rama `work/v10-consolidacion`, worktree `D:/KardexIntegracionV10`, sobre Claude
`5da3128`. Técnico `7250b8d`; visual: consultar `git log -2 --oneline`.

Instancia sintética: http://127.0.0.1:5210, `admin.v10`, clave con
`D:/KardexV10Local/copiar-clave-v10.ps1`. Continúa encendida para revisión.

Reporte: `.kardex-ai/V10_CONSOLIDACION.md`. Evidencia y capturas reales:
`.kardex-ai/evidence/v10_consolidacion/`. Instalaciones limpias: 402 PASS,
0 FAIL/ERROR/SKIP en el consolidado, intento del ejecutor y repetición preservados.
UI: 60 PASS + 8 de shell global a 1440/375. Los dos clústeres propios se
detuvieron y eliminaron. Backend/migraciones/instalador no cambiaron.

HYBRID V2 recuperado: shell global, compartidos, Stock, Movimientos y Productos
con detalle lateral; Entregas preservada. MASTER no se reinterpretó como otro
diseño. Pendiente: aceptación visual de propietario y suites históricas no
certificadas, clasificadas en `HISTORICAL_FAILURES.md`.

Gate activo V6 intacto; sucesor V10.1 candidato 43/43, no activo. Sin SUNAT,
despacho real, push, merge ni cambios en DEMO/piloto/QA/principal. No iniciar V11.
