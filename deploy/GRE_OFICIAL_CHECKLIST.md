# GRE oficial del primer cliente — checklist de conexión SUNAT

Estado actual: **SUNAT_REAL = PENDING**. No hubo ningún contacto con SUNAT, no se pidió token y no se usó ningún
certificado real. `emitir()` responde 409 y el worker productivo sale con código 78. Lo que sí funciona hoy, en ensayo
local, es el flujo completo con firma DEMO, XSD, ZIP/hash, outbox, worker HTTPS por loopback, ticket sintético, CDR
sintética, auditoría y descarga protegida. Todo queda marcado como simulado y nunca como aceptación oficial.

Cada punto exige evidencia escrita y un responsable. No se avanza al siguiente sin cerrar el anterior.

| # | Requisito | Quién lo aporta | Dónde lo exige Kardex |
|---|---|---|---|
| 1 | **RUC autorizado** del emisor (11 dígitos, activo y habido), coincidente con la empresa gestionada emisora | Cliente | `Habilitacion.ruc`; `configurar_contexto_gre` exige que la empresa emisora tenga ese RUC |
| 2 | **Certificado digital** de firma del emisor (PKCS#12), emitido por una CA acreditada y **registrado en SUNAT** para ese RUC | Cliente / CA | Custodia: el archivo y la clave nunca van al repositorio ni a los logs; se usa `referencia_custodia` |
| 3 | **Aplicación SOL / credenciales de API GRE** (client_id/secret y usuario secundario SOL con perfil GRE) | Cliente, desde el portal SOL | Custodia separada; nunca en el navegador, en variables de URL ni en el código |
| 4 | **Custodia de credenciales**: dónde se guardan, quién accede, rotación y revocación | Propietario + cliente | `ConfiguracionConexionOficial.referencia_custodia` (documento revisado) |
| 5 | **Perfil OAuth confirmado** (endpoint de token, scope y formato) contra la documentación vigente de SUNAT | Propietario, con revisión | `Habilitacion.perfil_token` + `referencia_perfil_confirmado` |
| 6 | **Representación de `hashZip`** confirmada (`hex` o `base64`) | Propietario, con evidencia de la documentación SUNAT | `Habilitacion.representacion_hashzip`; sin ese valor, el modo EMISION se rechaza (`REPRESENTACION_HASHZIP_NO_CONFIRMADA`) |
| 7 | **Anclas de confianza** para verificar la CDR (CA emisora y ancla SUNAT) | Propietario | Política de CDR (`persistencia_oficial.PoliticaCdr`); una CDR no verificada nunca es confiable |
| 8 | **Autorización de prueba de token** (modo `SOLO_TOKEN`) por escrito, con RUC, vigencia (≤366 días), responsable y referencia | Propietario | `Habilitacion(modo='SOLO_TOKEN', aprobado_por, aprobado_en, valido_hasta, referencia)` |
| 9 | **Prueba de token** en el servidor del cliente, sin transmitir ninguna guía. Se registra el resultado sin guardar el token | Operador autorizado | Conector productivo en modo `SOLO_TOKEN` |
| 10 | **Autorización de la primera GRE auténtica** (modo `EMISION`), una guía concreta, real y de bajo riesgo | Propietario + cliente | `Habilitacion(modo='EMISION')` + `/etc/kardex/GRE_WORKER_APROBADO` + activación explícita del worker |
| 11 | **Verificación del ticket y de la CDR auténtica**: el ticket viene de SUNAT, la CDR es descargable, su firma se verifica contra las anclas del punto 7, el estado coincide y la descarga protegida funciona | Operador + propietario | Columnas `recibo`/`aceptacion_sunat`/`cdr_confiable` y restricción `gre5e_official_states` (solo con origen `SUNAT_HTTPS` y hashes consistentes) |
| 12 | **Retorno controlado**: desactivar el worker, conservar la evidencia y decidir si se habilita la operación continua | Propietario | El servicio `kardex-gre-worker` sigue deshabilitado por defecto |

Reglas que no cambian:
- Una CDR sintética o de ensayo jamás pasa a oficial. La migración `d0e5f1a2026` lo impide en la base de datos
  (`GRE5E_IMMUTABLE_PROVENANCE`).
- **EMISION_OFICIAL = PASS** solo después del punto 11, con una CDR auténtica verificada. Antes de eso queda PENDING.
- Tener un RUC no habilita GRE oficiales: se necesitan los puntos 2–8.
