# Clasificación de fallos históricos

No se eliminaron tests, no se convirtieron fallos en SKIP y no se relajaron
aserciones ni permisos del producto. Los 402 controles vigentes de instalación
limpia son un conjunto explícito; no se anuncia PASS de toda la suite histórica.

Inventario conservado de Claude: 120 PASS, 11 FAIL, 3 ERROR, 70 SKIP y una
deselección, iguales antes/después de su corrección de integridad. Evidencia:
`D:/KardexV10Local/logs/h-inv-base.txt`, `inv-base.lst` y el reporte
`.kardex-ai/diagnostics/v10-demo-local/REPORTE_INTEGRIDAD_Y_LEGADO.md` del
repositorio principal.

| Casos | Causa verificada | Clasificación / resolución |
|---|---|---|
| 2 login de `test_multi_tenant_internal_files` | La aserción de línea 191 compara **toda** la auditoría LOGIN con una sola fila. El log muestra cuatro logins previos además del actual | Datos residuales de la base usada por el ejecutor. Las instalaciones nuevas parten solo de su administrador y ejercen login real; no se cambia auditoría para satisfacer el test |
| 7 `test_mt12_*`: HSE, cinco revocaciones, creación de usuario | `Trace.snapshot()` enumera todas las tablas y hace SELECT usando el rol de aplicación. El log demuestra `InsufficientPrivilege` sobre `gre5e_worker_scope`, tabla restringida al worker | Diagnóstico incompatible con la separación vigente de privilegios. No se concede SELECT al rol de aplicación. Estos tests no quedan certificados por esta ola |
| 3 ERROR `test_mt12_*`: viaje compuesto y dos colas | El fixture `inventory` exige exactamente un `requerir_permiso` por función decorada. La ruta de capacidades autenticada no usa esa forma de guardia | Fixture obsoleto; no demuestra un error de migración. No se modifica una ruta para satisfacer el escáner |
| 2 catálogos de `test_multi_tenant_warehouse` | En línea 118 envía `tenant_id` ajeno dentro del alta y espera 201. `CompraProductoCrear` ahora declara `extra='forbid'`; el servidor devuelve 422 | Contrato histórico de entrada incompatible con la validación vigente. No se permite de nuevo seleccionar tenant desde el cuerpo. A/B verifica el catálogo por la API actual |
| 70 SKIP del barrido | Los tres archivos M05 seleccionados exigen `KARDEX_M05_FINAL_QA`, `KARDEX_M05_QA_CLOSEOUT` o `KARDEX_M05_ISOLATED`. Los dos primeros atan el fixture a la QA protegida `kardex_rhidroperu_qa_m05:55435` | Suites de otro entorno, no aplicables automáticamente a estas instalaciones. Se conservan sus guardas y no se activa QA para cambiar el contador |
| 1 junction deseleccionado por el ejecutor histórico | `foco_v10.sh` contiene `--deselect ...test_windows_junction_escape_rejected` | Cobertura histórica separada: integración V10 documenta el caso real 1/1. No se presenta como reejecutado |

Fallos recuperados del último trabajo parcial, no fallos del producto:

- Worker/CDR: 10 FAIL porque el test cargaba los RUC de `cliente_a/b.json`
  históricos. El plugin usa las configuraciones limpias; mismas aserciones,
  **18/18 PASS**, incluida clave ajena, emisor ajeno y CDR corrupta/simulada.
- Fecha operativa: 3 ERROR porque el nuevo ejecutor dejó DATABASE_URL/JWT del
  cliente A al ejecutar el test B. La repetición aislada con B pasa **11/11**.
  Se conservan `RESULTADOS.json` y `RETRY_ZONA.json`; el consolidado identifica
  explícitamente la sustitución del intento fallido del ejecutor.
- Autotubería asyncio: el plugin histórico podía tomar un puerto protegido y
  caer antes del producto. Se reutiliza `v10_loopback_pytest`, sin cambiar la
  política de red ni las listas de puertos protegidos.

Compatibilidad de bases antiguas: contrato independiente. Backend, instalador,
migraciones y deploy siguen byte a byte en `5da3128`. Se reutiliza la evidencia
de migración y piloto 39/39 del cierre anterior, sin ejecutar migraciones ni
restauraciones sobre una instalación protegida. No equivale a una nueva
certificación global de las suites históricas citadas arriba.
