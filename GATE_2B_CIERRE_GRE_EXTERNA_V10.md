# Gate 2B — Cierre de brechas de GRE externa (Kardex V10)

Fecha: 2026-11-07. Rama `work/v10-consolidacion`. Modelo comercial inicial: **GRE externa**. Todo en entornos sintéticos y desechables.
Sin despacho real, sin contacto con SUNAT, sin credenciales SOL ni certificados del cliente, sin migración de instalaciones persistentes.

```
GRE_EXTERNAL_DOCUMENTS             = PASS
GRE_TRANSPORT_DATA                 = PARTIAL  (catálogo 20 limitado a 01/04/13; ubigeo validado solo en formato)
GRE_CANCELLATION_AND_NONCONFORMITY = PASS
GRE_DOCUMENT_MATCHING              = PASS
FISCAL_ENTITY_SCOPING              = PASS
COMPANY_AUTHORIZATION_DESIGN       = PASS     (implementado inactivo: el modo REAL no se puede otorgar)
ATTACHMENT_BACKUP_RESTORE          = PASS
TENANT_ISOLATION                   = PASS
STOCK_INTEGRITY                    = PASS
MIGRATION_COMPATIBILITY            = PASS
SUCCESSOR_CONTRACT                 = PASS     (91 archivos, invariantes V10 PASS, 86/86, candidato inactivo)

UNRESOLVED_P0 = 0
UNRESOLVED_P1 = 0

GATE_2B          = PARTIAL   (única causa: catálogos oficiales completos de motivo y ubigeo no disponibles localmente)
TRIBUTARY_REVIEW = PENDING
PILOT            = NOT_AUTHORIZED
COMMERCIAL_READY = NO
V10_ACTIVE = NO · REAL_DISPATCH = DISABLED · SUNAT_REAL = NOT_CONTACTED
```

## 1. Cambios respecto del Gate 1

Código certificado en Gate 1: `1005bda`. Commits del Gate 2B (locales, sin push ni merge):

| Commit | Contenido | Brechas |
|---|---|---|
| `295b5fc` | Evaluación tributaria Gate 2A (documento) | — |
| `b1a13ae` | Migración aditiva `f9a0b1c2d3e4` y modelos; cabeza nueva en el instalador (139 permisos, sin permisos nuevos) | base común |
| `58c9e86` | Detección por contenido y cotejo local XML/PDF | 3 |
| `9db6ccc` | Entidad emisora única y habilitación firmada inactiva; script de operador | 4 |
| `b3b88d1` | Servicio y API: traslado, documentos, baja, no conformidad, regularización, aprobación de salida | 1–4 |
| `2f9a009` | Interfaz HYBRID V2 (componentes existentes); Entregas solo ofrece GRE vigentes aprobadas | 1–4 |
| `72e3d47` | Verificador de adjuntos tras respaldo o restauración | 5 |
| `fb1447c` | Suites del Gate 2B y contrato sucesor resellado | pruebas |
| (documental final) | Este informe, evidencia y ajuste de la regresión histórica | — |

Las fuentes probadas en la corrida final coinciden byte a byte con las confirmadas (`FUENTES_PROBADAS.json`).
No se modificó master, DEMO 5195, piloto, QA, principal ni la instancia 5210. No se rediseñó HYBRID V2.

## 2. Matriz de las cinco brechas

| Brecha | Implementación | Pruebas (suite final) | Estado |
|---|---|---|---|
| 1. Baja y no conformidad | Eventos de solo inserción `BAJA` / `NO_CONFORMIDAD` / `REGULARIZACION` con fecha, motivo, quién lo hizo en SOL, documento de respaldo, estado del traslado, situación del stock, vínculo con la salida y auditoría. Baja solo por los motivos de la RS 123-2022 art. 8.1 (antes del inicio; cambio de destinatario). Baja irreversible en BD. Una salida en cola se cancela (no aplicada por el cierre); una salida registrada se conserva y exige regularización trazable (devolución confirmada, nueva GRE o tratamiento documentado) por otra persona con permiso. No conformidad ≠ baja: la GRE sigue vigente pero no sustenta salidas. Nunca se repone stock por un cambio fiscal. | 29 | PASS |
| 2. Datos del traslado | Motivo (01/04/13), descripción (13), modalidad (01/02), destinatario, partida y llegada (ubigeo + dirección), peso y unidad, transportista (público), vehículo y conductor con licencia (privado), indicador M1/L, documentos relacionados. Obligatorios, condicionales y no aplicables según el XSL oficial de la GRE remitente (2.0.1, 01/10/2026). Instantánea inmutable (guarda en BD). Registro sin bloque de traslado aceptado por compatibilidad, pero esa GRE nunca puede aprobarse para salida. | 20 | PARTIAL (ver §8) |
| 3. Archivo oficial y cotejo | XML/PDF/imagen detectados por contenido (no por extensión ni tipo declarado); PDF íntegro (`%%EOF`); tamaño configurable 1–20 MB (`KARDEX_GRE_EXTERNA_MAX_MB`); SHA-256; XML con `defusedxml` (DTD/entidades rechazadas) y solo UBL DespatchAdvice tipo 09. Cotejo por campo: COINCIDE / DISCREPA / NO_VERIFICADO / NO_APLICA (RUC, serie-número, fechas, destinatario, motivo, modalidad, peso, ubigeos, transportista, placa, conductor y bienes por código). PDF/imagen: todos NO_VERIFICADO. Una discrepancia impide verificarla como válida; los no verificados los revisa la persona verificadora y quedan en auditoría. Versiones anteriores conservadas. Rotulado siempre «cotejo local, no oficial». | 16 | PASS |
| 4. Autorización empresarial | Una organización = una entidad emisora. Varias empresas activas sin habilitación que designe una → registro y salida bloqueados. Habilitación otorgada por el operador (`scripts/habilitacion_gre_externa.py`) con evidencia del representante o delegado facultado, responsables que aprueban cada salida, vigencia ≤ 366 días, revocación irreversible; firmada con el secreto de la instalación y ligada a clúster, base y organización (como el recibo de ensayo existente). Aprobación de cada salida por un responsable habilitado distinto de quien registró y de quien ejecuta. Edición directa en BD bloqueada; alteración con guardas desactivados invalida la firma. **Modo REAL no otorgable** (`MODO_REAL_HABILITABLE = False`); además `DESPACHO_REAL_AUTORIZADO = False` se mantiene. | 24 | PASS (inactivo) |
| 5. Respaldo y restauración de adjuntos | `deploy/scripts/backup.sh` (BD + storage, cifrado GPG) y `restore.sh` ejecutados tal cual en entorno desechable; `scripts/verificar_adjuntos.py` comprueba en origen y en la copia restaurada que cada registro apunte a un archivo existente, con el mismo SHA-256, dentro de storage y bajo la carpeta de su organización. | 8 | PASS |

Más 9 comprobaciones de aislamiento e integridad y 10 de interfaz. **Suite principal final: 116 PASS, 0 FAIL** (`SUITE_PRINCIPAL_116.json`).

## 3. Pruebas y evidencias

| Ejecución | Resultado | Evidencia |
|---|---|---|
| Suite principal Gate 2B (A y B limpias en F9; API, PostgreSQL e interfaz 1440/375) | 116/0 | `SUITE_PRINCIPAL_116.json`, capturas `ui-*.png` |
| Compatibilidad E8 → F9 con GRE externas históricas creadas por el código de `5f7d4d6` | 13/0 | `UPGRADE_E8_F9_13.json` |
| Batería histórica Gate 1 sobre F9, tal cual | 354/12 | `BATERIA_F9_TAL_CUAL.json`, `BATERIA_DIFERENCIAS.json` |
| Batería histórica Gate 1 sobre F9 con adaptador de datos PDF | 393/9 | `BATERIA_F9_PDF_COMPLETO.json` |
| Respaldo/restauración oficial y verificador (positivo y negativo) | PASS | `BACKUP.log`, `RESTORE.log`, `ADJUNTOS_*.json` |
| Contrato sucesor resellado | 91 archivos, 86/86 | `SUCCESSOR.log` |
| Graphify | sin símbolos faltantes ni nodos obsoletos | `GRAPH_REFRESH.log` |

Escenarios del encargo cubiertos por la suite principal: GRE externa completa; archivo válido e inválido (DTD/entidad, no GRE, binario disfrazado, PDF truncado, tamaño); discrepancias documentales; RUC equivocado; emisor ambiguo; baja antes del traslado; cambio de destinatario con salida y regularización por devolución; no conformidad total y parcial; baja con salida en cola y cierre de inventario posterior; ausencia de restitución indebida; idempotencia y concurrencia (4 salidas simultáneas → 1); permisos (registrador, responsable, verificador, consulta, almacén); separación entre empresas (tokens cruzados, B con GRE integrada); respaldo y restauración de adjuntos; hashes; históricos; bloqueo de despacho real (sin modo ensayo, modo REAL rechazado, habilitación revocada, vencida o alterada).

### Intentos fallidos conservados

`D:/KardexCertificacionV10/gate2b-intento1…3`, `gate2b-upgrade-intento-previo-renombrado` y logs `GATE2B_1…5.log`, `GATE2B_UPGRADE_1…3.log` (`INTENTOS.json`):
1. Captura incorrecta de errores de BD en la prueba (prueba).
2. **Defecto real del código nuevo**: regularizar con una devolución respondía 500 (`Movimiento` no tiene `tenant_id`); corregido acotando por el almacén, como el resto del sistema.
3. Carrera de carga en la prueba de interfaz (prueba).
4. **Defecto real del código nuevo**: una salida en cola cancelada por la baja figuraba como «Salida registrada»; corregido en `vistas_lista`.
5. **Invariante heredada `GUIA_INTERNA`** del contrato V10: el servicio no puede contener `numero_documento`. Se renombraron los campos de identidad (`destinatario_documento`, `conductor_documento`, `documento`) en lugar de debilitar la invariante.
6. Compatibilidad: el primer overlay histórico no incluía `deploy/migrations` (prueba).
Todos los defectos reales se corrigieron antes de los commits; la corrida final se hizo sobre el código confirmado.

## 4. Compatibilidad de migraciones y con el Gate 1

- **E8 → F9** sobre una base con GRE externas históricas (registradas, con evidencia, verificadas y con salida de ensayo): las 28 columnas originales, `entrega_operaciones`, `movimientos` y `stock_almacen` quedan idénticas; evidencias y constancias copiadas como documentos `HISTORICO` con la misma ruta y hash, sin cotejo ni tamaño inventados; columnas nuevas sin inferencias; 139 permisos; FK validadas; registro histórico protegido; una GRE histórica sin datos de traslado no puede aprobarse; admite nueva evidencia; adjuntos íntegros tras el upgrade.
- **Instalación limpia F9**: dos empresas, tablas nuevas vacías, 139 permisos.
- **Batería histórica del Gate 1 sobre F9**: sin cambios en todas las suites excepto `externa`, por el nuevo contrato intencional:
  - Tal cual (354/12): el PDF sintético de la suite (`%PDF-1.4\nGUIA SINTETICA`) no es un PDF íntegro y ahora se rechaza; el resto de `externa` y `O02` de `otros` caen en cascada (la suite no llega a recontratar GRE).
  - Con adaptador que solo añade `%%EOF` a esos PDF de prueba (393/9): `otros` 8/8; fallan **E35–E38, E41, E43–E45**, todas porque una salida ahora exige datos de traslado y aprobación de un responsable habilitado; y **E31**, artefacto del adaptador (compara el archivo descargado con el PDF sin `%%EOF`; la integridad de la descarga está cubierta por `documento_descargable_integro`).
- **Pruebas a repetir sobre el nuevo HEAD antes del piloto**: batería completa con la suite `externa` adaptada al contrato del Gate 2B (sustituida hoy por la suite principal del Gate 2B), recorridos de interfaz del Gate 1 y el gate oficial V6 estático en el principal. Las suites EPP, compras, recepción parcial, FIFO e inventario no dependen de los archivos cambiados y pasaron en la batería sobre F9.

## 5. Manejo de archivos

Ruta privada `storage/gre_externas/{organización}/{gre}/…` y `…/habilitaciones/` para la evidencia de facultades. Descarga solo con permiso de lectura (registro o verificación) y del mismo tenant. Documentos y eventos de solo inserción en BD; una nueva versión de la guía no borra la anterior. Sin eliminación automática. Política documental: retención no inferior al mayor entre cinco años y la prescripción, sujeta a la conformidad del especialista tributario y de protección de datos; no existe tarea de borrado.

Procedimiento de recuperación: `restore.sh <copia.tar.gpg> <base_nueva> <storage_nuevo>` (nunca sobre la base viva; rechaza base o storage existentes), luego `DATABASE_URL=<base_nueva> KARDEX_STORAGE_ROOT=<storage_nuevo>/storage python scripts/verificar_adjuntos.py --salida informe.json`; solo con resultado PASS se cambia `DATABASE_URL` de forma controlada. Ante ARCHIVO_AUSENTE o HASH_DISTINTO: no conmutar, restaurar otra copia y conservar el informe. Una copia restaurada **no hereda** las habilitaciones (ENTORNO_DISTINTO): deben otorgarse de nuevo.

## 6. Modelo de autorización empresarial

Representante legal o delegado facultado (evidencia firmada por el operador en la habilitación) → responsables designados que aprueban cada salida → otra persona ejecuta la salida en Entregas; quien registra la GRE no la verifica ni aprueba su salida; quien registra una baja o no conformidad no la regulariza. Auditoría de cada paso (usuario, fecha, empresa, habilitación). Revocación irreversible y vencimiento. Protección contra cambios no autorizados: guarda en BD y firma HMAC ligada al entorno. **Activar la operación real requiere** un cambio de código revisado (`MODO_REAL_HABILITABLE`, `DESPACHO_REAL_AUTORIZADO`), autorización del propietario, validación tributaria y aprobación del piloto.

## 7. Restricción fiscal por organización

Una organización operativa = una entidad emisora identificada por su RUC (única empresa activa, o la designada por la única habilitación vigente). El stock histórico no se reasigna y no se mezclan existencias: el stock sigue siendo por organización, preparado para una futura arquitectura multientidad (la habilitación ya referencia la empresa). Con dos empresas activas y sin designación, registro y salida quedan bloqueados.

## 8. Riesgos remanentes y pendientes

- **GRE_TRANSPORT_DATA = PARTIAL**: el catálogo 20 completo y el catálogo oficial de ubigeos no están en el bundle oficial fijado (el XSL los valida contra catálogos externos) y las páginas del portal rechazan la consulta automatizada. Se admiten solo los motivos 01, 04 y 13 (los de las entregas de Kardex; el resto se rechaza con un mensaje claro, no se inventan códigos) y el ubigeo se valida por formato. Cierre: incorporar los catálogos oficiales vigentes con su procedencia.
- El cotejo de bienes requiere que el XML identifique los bienes por el código del producto de Kardex; si no, queda NO_VERIFICADO y lo revisa la persona verificadora.
- La verificación manual sigue sin equivaler a una CDR; la validez probatoria debe confirmarla el especialista.
- El stock no es multientidad: el piloto debe limitarse a una empresa emisora por organización.
- P2/P3 del Gate 1 siguen abiertos (inventario físico y EPP).

## 9. Validaciones tributarias pendientes

Las once del Gate 2A siguen vigentes. Además: aplicabilidad de motivos distintos de 01/04/13 a la operación del cliente; plazo y forma de la no conformidad (RS 123-2022 art. 9.3); suficiencia de la evidencia de facultades del representante; política documental definitiva.

## 10. Criterios para iniciar el piloto

1. Catálogos oficiales completos (motivo, ubigeo) incorporados con procedencia, o aceptación expresa del subconjunto 01/04/13.
2. Conformidad escrita del especialista tributario y de protección de datos.
3. Suite `externa` histórica sustituida formalmente por la del Gate 2B y gate oficial V6 revisado por el operador autorizado.
4. Instalación del piloto desde cero con una sola empresa emisora; respaldo `backup.sh` programado y una restauración verificada con `verificar_adjuntos.py`.
5. Decisión del propietario sobre el cambio revisado que habilitaría el modo REAL, con la habilitación firmada por el representante del cliente.
6. Autorización expresa del piloto.

Detenido aquí: no se activó ninguna empresa, no se hizo migración persistente y no se inició el piloto.
