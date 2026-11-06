# Cierre funcional Kardex V10 — en curso

NO ES CERTIFICADO DE LANZAMIENTO. Base recuperada bcacb39, work/v10-consolidacion. HYBRID V2 congelado por decisión provisional del propietario. Fiscal aprobado en esta sesión; ver .kardex-ai/ESPECIFICACION_EMPRESA_COMPRADORA_V10.md. Instancia persistente de desarrollo 5210 no migrada.

| Módulo | Proceso | Resultado esperado | Resultado comprobado | Estado | Defecto | Corrección | Evidencia | Bloqueo comercial |
|---|---|---|---|---|---|---|---|---|
| Empresa | Instalación/configuración independiente | Base vacía, empresa/admin/módulos/almacenes/áreas propios | Nueva ejecución de instalación y flujo API77/77 sobre bcacb39 | PARTIAL | Ninguno en ese corte; falta certificar código final | Reutilizar instalador/configuraciones limpias | D:/KardexCierreFuncionalV10/FOCO1_OPERAR.log | Batería final pendiente |
| Compras | Requerimiento→cotización→orden→pago→recepción | Proceso completo por pantalla y API | 18 PASS focalizados: pago parcial por UI, saldo exacto, dos recepciones por UI6+4, reintento sin duplicación y negativas CONTABILIDAD/CONSULTA | PARTIAL | P1-REC-001 corregido | UI sobre API existente, cantidades por pago, bloqueo durante refresco | D:/KardexCierreFuncionalV10/RECEIPT_FOCUS_R2.log | Batería integral y cola por UI pendientes |
| Compras | Compradora fiscal | Selección explícita, snapshot inmutable, legado sin inferencias | Especificación aprobada; 21 verificaciones API/PG/frontend PASS, compilación frontend PASS; faltan versiones y cruce final | PARTIAL | P0-FISCAL-001: PDF consulta perfil actual | Migración aditiva, snapshot y selección; sin backfill | D:/KardexCierreFuncionalV10/FISCAL_FOCO4.log | Migración nueva desde cero verificada; compatibilidad con filas antiguas previa a migración y batería final pendientes |
| Maestros | Catálogo grande | Búsqueda y paginación servidor, selección después de primera página | 135 productos; páginas50/50/35, producto101 seleccionado y guardado por UI; 18 PASS focalizados | PARTIAL | P1-CAT-001 corregido | Paginación servidor optativa compatible y controles ERP existentes en consumidores | D:/KardexCierreFuncionalV10/CATALOG_FOCUS_R4.log | Batería integral y roles finales pendientes |
| Inventario | Stock/FIFO/anulación/físico | Contabilidad exacta e idempotencia | Referencia402PASS y baseline77; falta batería final | PARTIAL | Investigación en curso | No alterar reglas aprobadas | Evidencia previa preservada | Ensayo final pendiente |
| Entregas | GRE externa sintética | Guardián, una salida, reintentos/concurrencia y reversión | Referencia56/56 y suite anterior preservadas | NOT_RUN | Ninguno nuevo confirmado | No habilitar despacho real | .kardex-ai/evidence/v10_consolidacion | Ensayo actual pendiente |
| HSE | Módulo opcional | Procesos contratados completos y denegación cuando no contratado | Referencias previas preservadas | NOT_RUN | Investigación UI pendientes | Reusar contratos vigentes | Configuraciones A/B limpias | Ensayo actual pendiente |
| Seguridad/reportes | Roles, tenant y consultas | No cruce, documentos y saldos correctos | Evidencia previa; pruebas afectadas se harán primero | NOT_RUN | No atribuir PASS al código final aún | Mantener gates/contratos | Contrato candidato no activo | Batería final pendiente |

Defectos P0/P1 se corrigen por funcionalidad comprobada; P2/P3 se registran sin ola estética. P1-OC-001 corregido: seis comprobaciones con105 requerimientos; orden vinculada al más antiguo visible y consulta de segunda página observada. Evidencia: D:/KardexCierreFuncionalV10/ORDERS_FOCUS_R2.log.

FUNCTIONAL_CLOSURE=PARTIAL
V10_ACTIVE=NO
DEMO_5195=UNCHANGED
SUNAT_REAL=NOT_CONTACTED
REAL_DISPATCH=DISABLED
COMMERCIAL_READY=NO

Evidencia de trabajo: D:/KardexCierreFuncionalV10. PRESERVAR fixtures/recibos ante interrupción; cada ejecutor propio limpia sus clústeres en finally. No tocar clústeres ajenos ni borrar pg_wal. No se reescribieron commits previos ni los informes/handoff sin confirmar.

EPP_RETURNS_POLICY=PENDING_APPROVAL
EPP_RETURN_TRACEABILITY=NOT_IMPLEMENTED
EPP_REUSE_POLICY=PENDING_APPROVAL
EPP_STOCK_REINTEGRATION=DISABLED
La devolución general no se aplica automáticamente a dotaciones EPP. El propietario pidió documentar, sin implementar reintegros ni alterar consumos históricos.

P1-REC-002: recepción física parcial independiente del pago pendiente. F11 la exige; propuesta aprobada por el propietario en .kardex-ai/ESPECIFICACION_RECEPCION_PARCIAL_V10.md. El ensayo6+4 anterior corresponde a pagos distintos y no prueba4+2 contra un mismo pago6. RECEIPTS=PARTIAL hasta implementarla y probarla.
