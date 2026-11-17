# GRE remitente — operación SIMULADA y transición controlada a SUNAT real

Rama `work/v10-gre-e2e`. Complementa `deploy/GRE_OFICIAL_CHECKLIST.md`. Ningún paso de esta guía se ejecuta sin la
autorización escrita del propietario que se indica. Los secretos nunca se pegan en un chat, un argumento, un archivo en
claro ni un log: solo se escriben en la terminal del operador (getpass) y quedan en la custodia KXBK2 (DPAPI).

## 1. Modo SIMULADO (desarrollo y pruebas)

El flujo completo funciona sin SUNAT: Kardex crea la guía → valida → reserva el número → `preparar-envio` (XML UBL 2.1,
firma DEMO, XSD y reglas SUNAT, ZIP y hash, cola) → `worker simular` (simulador SUNAT local con TLS real, OAuth, ticket,
consulta y CDR firmada sintética) → la pantalla muestra el resultado y permite descargar el XML y la CDR.

    cd backend
    set KARDEX_GRE_WORKER_URL=<login dedicado gre_official_worker, solo en la terminal>
    python -m app.services.gre5e.worker simular --tenant 1 --empresa 1 --ruc <RUC de ensayo> --ciclos 4 --intervalo 2
    (escenarios: --escenario ACEPTADA | OBSERVADA | RECHAZADA | ERROR_SIN_CDR | PENDIENTE:<n>)

Todo resultado simulado se rotula «Simulación … sin validez ante SUNAT»: `simulado=true`, `aceptacion_sunat=false`,
`cdr_confiable=false`. La base de datos impide promover una fila simulada a oficial.

## 2. Requisitos reales del emisor (aporta el cliente; nada se inventa)

| Requisito | Estado | Dónde se usa |
|---|---|---|
| RUC del emisor, activo y habido, igual al de la empresa gestionada | Pendiente de confirmar | `habilitacion.ruc`, `empresas_gestionadas.ruc` |
| client_id / client_secret de la aplicación «KARDEX V10 GRE» | Registrados por el propietario en SOL | Custodia KXBK2 (no en el repositorio) |
| Usuario secundario SOL con perfil GRE y su clave | Pendiente | Custodia KXBK2 |
| Certificado digital PKCS#12 del emisor (CA acreditada, `serialNumber` = RUC, RSA ≥ 2048) registrado en SOL | Pendiente | Custodia KXBK2 (`--certificado-p12`) |
| CA emisora de ese certificado (PEM) | Pendiente | `anclas_emisor` |
| Certificado/CA con que SUNAT firma las CDR (PEM), de fuente auténtica | Pendiente | `politica_cdr.anclas` (sin ella, ninguna CDR real se acepta: queda «Requiere revisión») |
| Serie GRE remitente `T###` y punto de partida (dirección, ubigeo, establecimiento) | Pendiente | Maestros GRE de Kardex |
| Perfil OAuth (`STANDARD_FORM` o `GRE_MANUAL_LITERAL`) | Lo decide la prueba SOLO_TOKEN | `habilitacion.perfil_token` |
| Representación de `hashZip` (`hex` o `base64`) | Por confirmar con la documentación SUNAT vigente | `habilitacion.representacion_hashzip` |

La instancia OWNER 5230 es de ensayo: la custodia PRODUCCION se niega a cargar en ella (`KARDEX_ENSAYO_RECIBO`). La
conexión real se prepara en la instalación del cliente, bajo su cuenta de servicio.

## 3. Primera prueba OAuth real — modo SOLO_TOKEN (requiere la autorización 1 del propietario)

Obtiene y descarta un token. No envía ninguna guía. En la terminal del operador, bajo la cuenta de servicio:

    set KARDEX_GRE_ENTORNO=PRODUCCION
    set KARDEX_GRE_SECRETOS_DIR=<directorio de registros, fuera del repositorio>
    set KARDEX_GRE_CLAVES_DIR=<directorio de la clave, distinto del anterior>
    set KARDEX_GRE_IDENTIDAD_SERVICIO=<cuenta de servicio>
    python backend/scripts/secretos_emisor_v2.py iniciar-clave --entorno PRODUCCION
    python backend/scripts/secretos_emisor_v2.py guardar --entorno PRODUCCION --tenant <T> --empresa <E> --ruc <RUC> --revision R1
        (pide de forma oculta: client_id, client_secret, usuario SOL y clave SOL)
    python backend/scripts/secretos_emisor_v2.py activar --entorno PRODUCCION --tenant <T> --empresa <E> --ruc <RUC> --revision R1

Archivo `oficial.json` fuera del repositorio (el propietario firma la habilitación):

    {"tenant_id": <T>, "empresa_id": <E>,
     "habilitacion": {"ruc": "<RUC>", "modo": "SOLO_TOKEN", "perfil_token": "STANDARD_FORM",
                      "aprobado_por": "<propietario>", "aprobado_en": "<ISO8601 con zona>", "valido_hasta": "<ISO8601 con zona>",
                      "referencia": "<referencia de la autorización 1>"},
     "referencia_perfil_confirmado": "<documento>", "referencia_custodia": "<documento>", "referencia_identidad_emisor": "<documento>"}

    set KARDEX_GRE_OFICIAL_CONFIG=<ruta>\oficial.json
    cd backend
    python -m app.services.gre5e.worker solo-token --tenant <T> --empresa <E> --confirmo-solo-token "<referencia de la autorización 1>"

Resultado esperado: `{"modo":"SOLO_TOKEN","obtenido":true,"token_type":"Bearer","expira_en":...}`. Un 415
(`MEDIA_TYPE_NO_SOPORTADO`) indica el otro perfil: se repite con `GRE_MANUAL_LITERAL` solo con una nueva autorización.
Un 401 (`CREDENCIAL_RECHAZADA`) se corrige en la custodia; no se reintenta a ciegas.

## 4. Primera emisión legal (requiere la autorización 2, distinta de la 1)

Un traslado auténtico, de bajo riesgo, con los datos legales reales del contribuyente.

1. Guardar el certificado: `secretos_emisor_v2.py guardar ... --revision R2 --certificado-p12 <ruta>` y `activar ... R2`.
2. Crear la guía en Kardex con el traslado real, validarla y reservar el número (no prepararla todavía).
3. Cambiar `oficial.json`: `"modo": "EMISION"`, el perfil confirmado en el punto 3, `"representacion_hashzip"`,
   `"anclas_emisor": ["ca_emisora.pem"]`, `"politica_cdr": {"referencia": ..., "anclas": ["sunat_cdr.pem"], "clasificacion": []}`
   y `"guias_autorizadas": [<id de esa guía>]`. Solo las guías listadas pueden firmarse con el certificado real.
4. En Kardex, «Preparar envío»: se firma con el certificado del emisor (sin transmitir). El panel indica «Envío oficial».
5. Crear el archivo de aprobación del worker y ejecutar un ciclo:

       set KARDEX_GRE_WORKER_APROBADO=<ruta>\GRE_WORKER_APROBADO
       set KARDEX_GRE_WORKER_URL=<login dedicado>
       python -m app.services.gre5e.worker oficial --tenant <T> --empresa <E> --confirmo-emision "<referencia de la autorización 2>" --ciclos 4 --intervalo 5

6. En Kardex, «Actualizar estado»: ticket SUNAT; luego la CDR. Solo una CDR verificada contra `politica_cdr.anclas`
   muestra «Aceptada», «Aceptada con observaciones» o «Rechazada» con «CDR de SUNAT verificada». Cualquier otra
   situación queda «Requiere revisión» y nunca se reenvía automáticamente.
7. Retirar `KARDEX_GRE_WORKER_APROBADO` y volver la habilitación a SOLO_TOKEN o eliminar `oficial.json`.

Garantías del código: un POST cuyo resultado es incierto nunca se reenvía; un 401 de credenciales bloquea la cola
hasta que el operador actúe; un trabajador interrumpido se recupera sin reenviar; cada transición queda en la cadena
de auditoría con hash; cada empresa usa su propio login de trabajador y su propio RUC.
