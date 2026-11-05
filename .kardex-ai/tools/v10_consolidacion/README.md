# Consolidación V10: recuperar, reproducir y revisar

Continúa `5da3128`, con el trabajo parcial recuperado de
`D:/KardexV10Local/herramientas/instalacion_limpia_v10.py` y `ab_v10.py`.
No utiliza `seed.dump`, secretos reales ni bases anteriores. No activa V10.

Desde `D:/KardexIntegracionV10`, con el Python instalado del proyecto:

```powershell
D:/proyectos/kardex-rhidroperu/backend/.venv/Scripts/python.exe .kardex-ai/tools/v10_consolidacion/instalacion_limpia_v10.py nueva-ejecucion
D:/proyectos/kardex-rhidroperu/backend/.venv/Scripts/python.exe .kardex-ai/tools/v10_consolidacion/verificar_hybrid_v2.py
```

El primer comando crea dos clústeres sintéticos en los puertos 55481/55482,
aplica el instalador vigente, opera por API y verifica su independencia.
Escribe recibos con identidad y receta; en `finally` comprueba la parada antes
de eliminar los clústeres propios. Rechaza directorios ocupados sin recibo y
conserva directorios compartidos. No usar `--conservar` para una corrida normal.

Reutiliza las suites existentes en el repositorio principal:
`.kardex-ai/diagnostics/comercial-multicliente-v1`,
`.kardex-ai/diagnostics/comercial-post-v9/integracion`, sus plugins de aislamiento
y el bundle de validación de `D:/KardexV2Dev/gre/bundle`. Son dependencias de
verificación conservadas; no son datos empresariales ni una semilla de base.
La receta requiere este workspace y PostgreSQL 18 instalado. No pretende ser
un ejecutor portable a otra máquina.

El plugin `clean_config_pytest` cambia únicamente los RUC del test worker para
que coincidan con las dos configuraciones nuevas. Mantiene sus 18 aserciones.
Cada suite de fecha usa la conexión y JWT de su propio cliente.

El segundo comando usa Chrome headless con perfil desechable y resolución
de Internet bloqueada. Navega la instancia sintética 5210, abre formularios sin
guardar, comprueba teclado/foco, estados vacíos y errores, y conserva capturas
a 1440/375. Las claves se leen del almacén DPAPI sintético local, sin imprimirlas.

La instancia navegable sigue usando `D:/KardexV10Local/iniciar-v10.ps1`.
Su helper local `herramientas/v10.py` ahora espera `work/v10-consolidacion`.
Para reconstruir lo servido, usar el config existente
`D:/KardexV10Local/herramientas/vite.v10local.config.mjs`.

Evidencia compacta: `.kardex-ai/evidence/v10_consolidacion/`.
Intentos y logs originales: `D:/KardexV10Local/evidencia/limpio/codex-1/`.
