# Gate 2A — Evaluación tributaria y preparación comercial de Kardex V10

Fecha: 2026-11-07. Rama `work/v10-consolidacion`, HEAD `5f7d4d6` (código certificado `1005bda`).
Alcance autorizado: investigación de documentación pública, análisis del código existente y propuesta.
No hubo emisión, consulta autenticada, verificación operativa ni comunicación con servicios SUNAT. No se usó Clave SOL,
no se implementó nada nuevo ni se migró ninguna base.

> Esta evaluación técnica **no sustituye** la conformidad de un contador o especialista tributario. Todo lo marcado
> como «pendiente de especialista» requiere su revisión antes del piloto.

```
GATE_1                   = PASS
GATE_2A                  = DOCUMENTED
EXTERNAL_GRE_READINESS   = GAPS
INTEGRATED_GRE_READINESS = GAPS
FISCAL_BUYER_IDENTITY    = PARTIAL
TRIBUTARY_REVIEW         = PENDING
GATE_2B                  = NOT_AUTHORIZED
PILOT                    = NOT_AUTHORIZED
COMMERCIAL_READY         = NO
V10_ACTIVE = NO · REAL_DISPATCH = DISABLED · SUNAT_REAL = NOT_CONTACTED
```

---

## 0. Fuentes consultadas (fecha de consulta: 2026-11-07)

| # | Fuente oficial | Fecha / versión | Uso | Cómo se leyó |
|---|---|---|---|---|
| F1 | RS N.° 000108-2026/SUNAT — https://www.sunat.gob.pe/legislacion/superin/2026/000108-2026.pdf | 29/05/2026, **vigente desde 01/06/2026** | Cambios recientes a GRE (sujetos obligados, documentos relacionados, GRE por evento, fecha de inicio de traslado, anexos técnicos de la RS 097-2012) | PDF oficial, texto extraído completo |
| F2 | RS N.° 000123-2022/SUNAT — https://www.sunat.gob.pe/legislacion/superin/2022/123-2022.pdf | 08/07/2022 y modificatorias | Designación de emisores, sistemas de emisión, baja, no conformidad, entrega de la GRE | PDF oficial, texto extraído |
| F3 | RS N.° 000133-2025/SUNAT — https://www.sunat.gob.pe/legislacion/superin/2025/000133-2025.pdf | 24/04/2025 | Confirma: «según el anexo X … a partir del 1 de enero de 2024 todos los sujetos deben emitirlas en forma electrónica» | PDF oficial |
| F4 | RSNATI N.° 000026-2025-SUNAT/700000 — https://www.sunat.gob.pe/legislacion/superAdjunta/rsnati/2025/rsnati-000026-2025.pdf | 25/06/2025 | Prórroga de la facultad discrecional de no sancionar infracciones GRE (num. 5 y 9 art. 174 CT) detectadas **hasta el 30/06/2026** | PDF oficial |
| F5 | Manual de servicios web de la plataforma nueva GRE — https://cpe.sunat.gob.pe/sites/default/files/inline-files/Manual_Servicios_GRE%20(1)_0.pdf | Portal lo indica «Actualizado 04/10/2022»; sha256 `d69739d56a1b75ce…` = el fijado en `gre5e/oauth.py` | Autenticación REST, manejo de errores | PDF oficial descargado y comparado por hash |
| F6 | Paquetes XSD/XSL GRE (enlaces de https://cpe.sunat.gob.pe/node/116) | XSD 2.1 (13/07/2022); XSL 2.0.1 (**01/10/2026**) | Validación de estructura y reglas | Ya descargados el 2026-10-27 con recibo y hash (`D:/KardexV2Dev/gre/bundle/MANIFEST.json`) |
| F7 | Código Tributario, Libro II Título IV, art. 87 — https://www.sunat.gob.pe/legislacion/codigo/libro2/titulo4.htm | Texto consolidado del portal | Conservación de libros, registros y documentos | Resultado de búsqueda en dominio oficial; **las versiones mostradas difieren** (ver §11) |
| F8 | RS N.° 286-2009/SUNAT (libros electrónicos; Formato 13.1) — https://www.sunat.gob.pe/legislacion/superin/2009/rs286.doc | 2009 y modificatorias | Registro de Inventario Permanente Valorizado | Referencia; umbrales no confirmados en texto oficial vigente |

Limitaciones: las páginas HTML de cpe.sunat.gob.pe (`node/116`, `node/122`, `tipos_de_comprobantes/guiaderemision`) respondieron
**403** a la consulta automatizada; no se intentó eludirlo. No se encontró en dominio oficial una prórroga de la facultad discrecional
posterior al 30/06/2026, ni confirmación oficial de un ambiente de pruebas («beta») para GRE. Las normas citadas dentro de F1/F2
(RS 007-99, 188-2010, 097-2012, 255-2015) no se leyeron por separado. Fuentes secundarias consultadas solo como orientación y
señaladas como tales.

---

## 1. Estado actual del flujo GRE en Kardex V10 (verificado en código)

Dos caminos excluyentes por organización según el módulo `gre`:

**A. GRE externa** (`backend/app/services/gre_externa.py`, pantalla `/almacen/gre-externas`, certificado por UI en Gate 1):
- Solo si la organización **no** tiene GRE integrada (409 en caso contrario).
- Registro: RUC emisor (debe ser una empresa activa de la organización y coincidir con la del proyecto si el proyecto la tiene),
  serie (4 caracteres), número, fecha de emisión, fecha de inicio de traslado, proyecto y materiales (producto, cantidad). Duplicado → 409.
- Evidencia: archivo (PDF/JPG/PNG ≤10 MB, contenido validado), sha256, almacenamiento privado.
- Validez: **atestación humana** de una persona distinta del registrador (permiso `ordenes_compra.aprobar`), con fecha de
  consulta, observación, contraste de emisor y traslado y constancia distinta del documento de la guía. Estados: PENDIENTE →
  PENDIENTE_VERIFICACION → VERIFICADA_MANUAL / INCIERTA / RECHAZADA. La pantalla advierte que no equivale a una CDR.
- Salida de stock: solo con `DESPACHO_REAL_AUTORIZADO = True` (constante en código, hoy `False`) o en ensayo rotulado; exige
  VERIFICADA_MANUAL, coincidencia de proyecto, fecha de traslado y materiales, y una sola salida por GRE.

**B. GRE integrada** (`gre.py`, `gre_xml.py`, `gre_firma.py`, `gre5e/*`, `deploy/GRE_OFICIAL_CHECKLIST.md`):
- Implementada de extremo a extremo en **modo ensayo e inerte**: XML UBL DespatchAdvice (motivos 01/04/13, bienes ordinarios,
  un vehículo/conductor o transporte público), firma XMLDSig (productiva solo con certificado de CA del RUC), validación XSD/XSL
  local, ZIP y hash, outbox con aislamiento por empresa (RLS), worker, conector HTTPS real bloqueado por `Habilitacion` por RUC y
  con vencimiento, verificación de CDR con firma y ancla de confianza (hoy **ninguna registrada** → toda CDR es NO_CONFIABLE),
  custodia de secretos cifrada por ámbito (inerte).
- `emitir()` responde 409 y el worker productivo termina con código 78. Stock sale solo tras aceptación con CDR verificada.
- Ambigüedades documentadas y **no resueltas por suposición**: perfil del token (F5 dice cabecera JSON y cuerpo form-urlencoded) y
  representación de `hashZip`.

## 2. Comparación GRE externa vs. integrada

| Aspecto | A. Externa (SEE-SOL / app SUNAT) | B. Integrada (SEE-Del contribuyente vía API REST) |
|---|---|---|
| Quién emite | El contribuyente remitente, en el canal de SUNAT, con su Clave SOL y fuera de Kardex | El contribuyente remitente desde su sistema (Kardex) con su certificado y credenciales API |
| Responsabilidad | Del emisor; Kardex solo registra y controla la salida | Del emisor; Kardex genera, firma y transmite en su nombre → mayor responsabilidad técnica del proveedor de software |
| Acreditación de validez | Consulta humana en SUNAT + constancia; no hay CDR (SEE-SOL emite directamente) | CDR de SUNAT verificable criptográficamente; la GRE solo se entrega con CDR aceptada (F2, art. 4.6) |
| Credenciales en Kardex | Ninguna (requisito ya cumplido) | client_id/secret + **usuario y contraseña SOL** (F5: `grant_type=password`, `username=RUC+usuario SOL`) + certificado PKCS#12 |
| Relación con stock | Salida única tras verificación, cotejo de proyecto, fecha y materiales | Salida única tras CDR aceptada y verificada |
| Doble digitación | Sí (SUNAT y Kardex) → riesgo de discrepancias | No |
| Complejidad / riesgo técnico | Baja–media | Alta: certificados, custodia, cambios normativos (p. ej. F1 modifica anexos técnicos), operación continua |
| Baja / por evento | Se hacen en SOL (F2 art. 8; GRE por evento solo por SEE-SOL) | Baja por SOL; GRE por evento también solo por SEE-SOL (F2) → el modelo B igual necesita SOL para eventos |
| Pruebas | Sin contacto con SUNAT | Sin ambiente de pruebas oficial confirmado: la primera prueba sería una GRE real (dar de baja si no se inicia el traslado, F2 art. 8.1 a) |

## 3. Matriz de requisitos oficiales y evidencia

Tipo: **L** legal · **T** técnico · **C** decisión comercial · **E** pendiente de especialista.

| # | Requisito | Tipo | Fuente | Estado en Kardex | Evidencia |
|---|---|---|---|---|---|
| R1 | Desde 01/01/2024 todos los obligados emiten GRE electrónica | L | F3 | Cubierto por diseño: Kardex no emite guías físicas | F3 |
| R2 | La GRE se emite por SEE-SOL o SEE-Del contribuyente; OSE no figura | L/T | F2 (RS 255-2015 art. 2-A modificado) | A usa SEE-SOL; B corresponde a SEE-Del contribuyente | F2; fuentes secundarias contradictorias sobre OSE → E |
| R3 | Baja solo por SOL: antes del inicio del traslado, o por cambio de destinatario durante el traslado; no si hay GRE por evento | L | F2 art. 8 | **Brecha**: Kardex no registra baja ni revierte salidas asociadas | `gre_externa.py` (estados sin BAJA) |
| R4 | GRE por evento (solo SEE-SOL); nuevos supuestos desde 01/06/2026 (cambio de conductor, cambio de cita portuaria) | L | F1 art. 6; F2 | **Brecha**: no se registra ni se vincula | — |
| R5 | No conformidad del destinatario por SOL hasta el día 7 del mes siguiente | L | F2 art. 9 | **Brecha** (solo relevante si el destinatario con RUC es otro) | — |
| R6 | Entrega de la GRE al destinatario/transportista por medios electrónicos; si es SEE-Del contribuyente, solo con CDR aceptada | L | F2 art. 4.6 | B: diseño ya condiciona a CDR verificada; A: fuera de Kardex | `cdr_real.py`, `GRE_OFICIAL_CHECKLIST.md` #11 |
| R7 | Requisitos mínimos de la GRE remitente (Anexo V RS 123-2022 y RCP art. 19) | L/T | F2 | B: perfil XML limitado a motivos 01/04/13 y bienes ordinarios; A: Kardex no guarda motivo, partida/llegada, destinatario, transporte ni peso | `gre_xml.py` docstring |
| R8 | Fecha de inicio de traslado obligatoria cuando el remitente consigna datos del transportista para exceptuarlo | L/T | F1 art. 4.2 (v) | A: Kardex sí guarda fecha de traslado; B: **verificar** XSL 2.0.1 contra `gre_xml.py` | F6 (XSL 01/10/2026) |
| R9 | Anexos técnicos 8, 12, 13, 14 y 28 de la RS 097-2012 modificados desde 01/06/2026 | T | F1 art. 5 | B: **revalidar** perfil, catálogos y reglas; el XSL fijado (01/10/2026) es posterior, el XSD (2022) no cambió | F6 |
| R10 | Autenticación REST por token: credenciales API generadas en SOL; `grant_type=password` con RUC+usuario SOL y contraseña SOL; token ~1 h | T | F5 | B: modelado sin perfil por defecto; custodia inerte; **decisión C/E sobre custodia de credenciales SOL** | `oauth.py`, `credenciales.py`, `secretos_proveedor.py` |
| R11 | Errores 422 con códigos funcionales; no reenviar sin cambios (400) | T | F5 Anexo I | B: conector no reintenta POST incierto | `sunat_real.py`, `service.py` |
| R12 | Certificado digital de firma registrado en SUNAT para el RUC | L/T | Checklist #2 (requisito de SEE-Del contribuyente) | B: exigido por `firma_real.py`; no hay certificado | E (confirmar normativa vigente de certificados) |
| R13 | Conservar libros, registros y documentos 5 años o mientras no prescriba (el mayor) | L | F7 | Archivos privados + respaldo cifrado `deploy/scripts/backup.sh` (BD + storage); **no hay política de retención ni prueba de restauración del storage** | `backup.sh`, Gate 1 (solo BD) |
| R14 | Registro de inventario permanente valorizado / en unidades según ingresos (Formato 13.1) | L | F8 + Reglamento LIR (no leído) | **Brecha/E**: Kardex valoriza FIFO por organización, no por contribuyente, y no exporta formato PLE | Modelos `almacenes`, `movimientos` sin empresa |
| R15 | Sanciones art. 174 num. 5 y 9 CT; facultad discrecional hasta 30/06/2026 | L | F4 | Informativo: después del 30/06/2026 no se encontró prórroga oficial | F4; E |
| R16 | Remitente = propietario o poseedor al inicio del traslado (salvo sujetos 1.3–1.6) | L | F1 art. 3.2 (RCP art. 18) | **Brecha**: el stock no registra a qué RUC pertenece | §6 |

## 4. Brechas verificadas del código

**Modelo A (GRE externa)**
1. Sin estado de **baja** ni de **no conformidad**, ni reversión o reasignación de una salida si la GRE se dio de baja en SOL (R3, R5).
2. Sin vínculo con **GRE por evento** (R4).
3. Metadatos mínimos: no guarda motivo de traslado, puntos de partida y llegada (ubigeo), destinatario, modalidad, transportista,
   vehículo, conductor ni peso. El cotejo de salida no detecta una guía con punto de llegada distinto al proyecto (R7).
4. La evidencia es un archivo libre; no se exige ni interpreta el XML o PDF de SUNAT para contrastar automáticamente RUC,
   serie-número y materiales. La validez depende solo de la atestación humana.
5. La autorización real de despacho es una **constante de código** (`DESPACHO_REAL_AUTORIZADO`), sin aprobación por
   organización ni registro de quién la habilitó.
6. Una GRE ↔ una salida: no contempla entregas parciales ni una GRE con varias operaciones.
7. Devoluciones y traslados internos entre almacenes propios (motivo 04) no se vinculan a GRE (**verificar** con especialista si
   aplican en la operación del cliente).

**Modelo B (GRE integrada)** — las 12 condiciones de `deploy/GRE_OFICIAL_CHECKLIST.md` siguen abiertas, en particular:
certificado, credenciales API y usuario SOL secundario, custodia, perfil de token y `hashZip` confirmados, anclas de confianza de
CDR, autorización de prueba de token y primera emisión real. Además: revalidar anexos técnicos tras F1 (R9), ampliar el perfil XML
si la operación necesita otros motivos, la baja y la GRE por evento siguen requiriendo SOL (R3, R4), y no hay ambiente de pruebas
oficial confirmado.

**Transversales**
- Las tablas `almacenes`, `stock_almacen`, `movimientos`, `documentos_compra` y `movimientos_financieros` **no tienen
  entidad jurídica (RUC)**. `proyectos.empresa_id` es opcional (R14, R16, §6).
- Los documentos de compra se guardan como expediente de archivos, sin datos estructurados de la factura (RUC emisor y adquirente,
  serie, IGV) ni validación de comprobantes contra SUNAT.
- El respaldo con storage (`backup.sh`/`restore.sh`) existe, pero el Gate 1 solo certificó la restauración de la BD (R13).

## 5. Riesgos tributarios y operativos

| Riesgo | Modelo | Impacto | Mitigación propuesta |
|---|---|---|---|
| Salida de stock con una GRE luego dada de baja en SOL | A | Kardex muestra traslado sustentado inexistente | Estado BAJA + reversión controlada antes del piloto |
| Discrepancia entre la GRE emitida en SOL y lo registrado en Kardex | A | Datos de traslado incoherentes ante fiscalización | Exigir XML/PDF oficial y cotejo automático de campos clave |
| Confundir verificación interna con aceptación oficial | A | Falsa seguridad | Ya mitigado en UI y API; mantener rótulos y no exponer «CDR» |
| Custodia de usuario y contraseña SOL por un tercero | B | Riesgo legal y de seguridad alto (suplantación, fraude) | Usuario SOL secundario con perfil mínimo, custodia cifrada, rotación, contrato y aceptación del cliente (E) |
| Primera prueba = GRE real | B | Guía oficial con errores | GRE de bajo riesgo con baja planificada antes del traslado (F2 art. 8.1 a) y autorización escrita |
| Cambios normativos frecuentes (p. ej. F1) | B | Rechazos o guías inválidas | Proceso de vigilancia normativa y revalidación del bundle |
| Stock por organización y no por RUC en grupos con varias empresas | A/B | Kardex valorizado y remitente no atribuibles a un contribuyente | Restringir el piloto a una sola empresa emisora o decidir el modelo por RUC (§6) |
| Pérdida de evidencias (storage) | A/B | Incumplimiento de conservación 5 años | Certificar `backup.sh`/`restore.sh` con storage y política de retención |
| Fin de la facultad discrecional (30/06/2026) | A/B | Sanciones por GRE incorrectas | Confirmar vigencia con especialista (E) |

## 6. Pendientes de identidad fiscal

Verificado:
- **Órdenes de compra: PASS.** Empresa compradora explícita (principal o vinculada, activa, datos fiscales completos),
  instantánea inmutable de razón social, RUC, domicilio y dirección; el PDF usa la instantánea; las nuevas versiones heredan
  la identidad; empresa ajena, inactiva o incompleta rechazada (`ESPECIFICACION_EMPRESA_COMPRADORA_V10.md`, Gate 1).
- **Órdenes históricas sin instantánea:** se conservan sin completar ni regenerar (política aprobada). No se inventa identidad.
- **Emisor de GRE externa:** debe ser una empresa activa de la organización y coincidir con la empresa del proyecto, si este la tiene.
- **Separación de organizaciones:** certificada en Gate 1.

Decisiones pendientes (no hay regla aprobada):
1. ¿El stock, el Kardex valorizado y los almacenes pertenecen a un **RUC concreto** cuando la organización tiene varias empresas?
   Hoy son por organización. Afecta al remitente (R16) y al registro de inventario (R14).
2. ¿`proyectos.empresa_id` debe ser obligatorio para operar con GRE? Hoy es opcional.
3. ¿Correspondencia **factura ↔ orden**: el adquirente de la factura debe coincidir con la empresa compradora de la OC? Hoy no se
   registra ni se valida.
4. ¿La numeración de OC sigue siendo por organización o por compradora? Ya se aprobó por organización; confirmar con especialista.

## 7. Recomendación para la primera versión comercial

**Iniciar con el Modelo A (GRE externa)** para una sola empresa emisora por instalación, por estas razones:
- Ya está certificado por API e interfaz; no exige custodiar Clave SOL ni certificados, y la responsabilidad de emisión queda en
  el canal oficial de SUNAT.
- El Modelo B igual necesita SOL para la baja y la GRE por evento, carece de ambiente de pruebas oficial confirmado e implica
  custodia de credenciales SOL (riesgo y decisión contractual relevantes).
- Brechas de A cerrables con alcance acotado: baja/no conformidad con reversión, metadatos mínimos del traslado, aporte del XML
  o PDF oficial con cotejo, autorización de despacho por organización y certificación del respaldo con storage.

**Modelo B como fase posterior (Gate 2B)**, solo después de operar A, con decisión expresa sobre custodia de credenciales SOL y
siguiendo el checklist oficial existente, iniciando por la prueba de token (`SOLO_TOKEN`) y una única GRE de bajo riesgo.

## 8. Costos y complejidad relativos (sin cifras)

| Componente | A | B |
|---|---|---|
| Desarrollo pendiente | Bajo–medio (estados, metadatos, cotejo, reversión) | Medio–alto (revalidación normativa, activación, custodia, operación) |
| Costos de terceros del cliente | Ninguno adicional al acceso SOL | Certificado digital de CA acreditada (costo recurrente) |
| Operación diaria | Doble digitación y verificación humana por guía | Automática, con monitoreo de cola y CDR |
| Mantenimiento normativo | Bajo (SUNAT valida en su portal) | Alto (XSD/XSL, catálogos, anexos) |
| Riesgo legal y de seguridad | Bajo | Alto (credenciales SOL y firma en nombre del cliente) |
| Soporte | Bajo | Medio–alto (incidencias de transmisión, rechazos) |

## 9. Pruebas necesarias antes del piloto

1. Revisión del especialista tributario sobre §3, §6 y §11, por escrito.
2. Cerrar y probar las brechas A1–A5 en entornos sintéticos: baja antes del inicio y por cambio de destinatario, con reversión y
   auditoría; rechazo de GRE con punto de llegada o materiales distintos; doble salida; permisos.
3. Certificar `deploy/scripts/backup.sh` y `restore.sh` con storage: restaurar evidencias y verificar hashes.
4. Ensayo de una instalación del piloto (una empresa emisora) desde cero con datos del cliente aportados y revisados por él,
   sin migrar históricos sin autorización.
5. Prueba de aceptación de usuario: registro de GRE emitida en SEE-SOL real por el cliente (fuera de Kardex), verificación por
   una segunda persona y salida, solo cuando el propietario autorice el despacho real para esa organización.
6. Si se elige B en el futuro: pasos 1–12 de `GRE_OFICIAL_CHECKLIST.md`, más la revalidación de anexos tras F1.

## 10. Decisiones que requieren autorización del propietario

1. Modelo inicial: A (recomendado), B o ambos por organización.
2. Alcance del cierre de brechas A1–A5 (es nueva funcionalidad y requiere autorizar Gate 2B o un gate de desarrollo).
3. Mecanismo de autorización del despacho real por organización, que sustituya la constante de código, y quién la firma.
4. Modelo de entidad jurídica del stock (§6.1) o restricción del piloto a una empresa emisora.
5. Política de retención y respaldo de evidencias (plazo, ubicación, responsable).
6. Para B: aceptación de custodiar credenciales SOL y certificados del cliente, condiciones contractuales y responsable.
7. Cliente y fecha del piloto (PILOT = NOT_AUTHORIZED).

## 11. Aspectos que requieren revisión de especialista tributario

1. Vigencia actual de la facultad discrecional de sanciones GRE después del 30/06/2026 (F4).
2. Si la GRE remitente puede emitirse hoy mediante OSE (F2 frente a fuentes secundarias contradictorias).
3. Requisitos mínimos aplicables a las operaciones del cliente (motivos, puntos, transporte público o privado, subcontratación)
   y si Kardex debe conservarlos además de SUNAT.
4. Obligación de Registro de Inventario Permanente Valorizado o en unidades según los ingresos del cliente, formato 13.1 y
   umbrales vigentes del Reglamento de la LIR (no confirmados en texto oficial).
5. Texto vigente del art. 87 num. 7 del Código Tributario (plazo de conservación: el portal muestra redacciones distintas).
6. Tratamiento de traslados entre almacenes propios, devoluciones desde obra y entregas a terceros en obra.
7. Correspondencia factura ↔ compradora y su impacto en crédito fiscal y costo de existencias.
8. Responsabilidad del proveedor de software al emitir en nombre del cliente (Modelo B) y custodia de credenciales SOL.
9. Validez probatoria de la verificación manual (consulta del cliente en SUNAT + constancia) frente a una fiscalización.

---

Detenido aquí. No se inicia Gate 2B, integración, migración, prueba real ni piloto sin autorización expresa.
