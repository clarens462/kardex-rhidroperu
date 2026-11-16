# GRE: custodia de credenciales SUNAT v2 (Security Preflight V2)

Rama `fix/v10-gre-credentials-security-v2`, desde el candidato `84d521c`. Almacenamiento de producción elegido: **WINDOWS_LOCAL_DPAPI**. Cloudflare Pages y `ganvexa.online` solo sirven la web pública: no guardan, reciben ni sirven ningún secreto.

**Nada se transmite a SUNAT:**
- `POST /api/gre/guias/{id}/emitir` sigue devolviendo 409;
- `DESPACHO_REAL_AUTORIZADO = False` y `MODO_REAL_HABILITABLE = False`;
- ninguna ruta ni `main.py` importa los módulos de secretos;
- no hay credenciales reales cargadas.

## Módulos

| Archivo | Papel |
|---|---|
| `backend/app/services/gre5e/custodia_clave_dpapi.py` | Clave maestra protegida con DPAPI (H1) |
| `backend/app/services/gre5e/secretos_proveedor_v2.py` | Registros cifrados por entorno, índice autenticado y revisiones (H2, H3, H5) |
| `backend/app/services/gre5e/secretos_errores.py` | Un código por causa (H5) |
| `backend/app/services/gre5e/secretos_respaldo.py` | Respaldo y restauración cifrados (H7) |
| `backend/scripts/secretos_emisor_v2.py` | Única herramienta del operador (H3) |
| `backend/scripts/secretos_emisor.py` | **Retirado.** Leía un JSON en claro; ahora se niega a ejecutarse sin leer nada |
| `backend/app/services/gre5e/secretos_proveedor.py` | Legado. Solo cambia H5; sigue sirviendo el material **sintético** de preparación |

## H1: clave maestra

**DPAPI de usuario, no de máquina.**
- `CRYPTPROTECT_LOCAL_MACHINE` permitiría descifrar la clave a cualquier proceso del equipo.
- Con DPAPI de usuario solo la descifra la cuenta que ejecuta Kardex.
- Se reutiliza `win32crypt`, que ya usan las herramientas `.kardex-ai` y que `requirements.txt` declara para win32.
- Se añade `CRYPTPROTECT_UI_FORBIDDEN`, para que un servicio nunca muestre diálogos.

**Identidad de servicio explícita.**
- En PRODUCCION, `KARDEX_GRE_IDENTIDAD_SERVICIO` (`DOMINIO\cuenta` o SID) es obligatoria.
- Si el proceso corre con otra cuenta: `IDENTIDAD_DE_SERVICIO_DISTINTA`.
- Recomendado: una cuenta local dedicada, sin sesión interactiva y con perfil cargado, que ejecute el backend y nada más.
- Las cuentas virtuales `NT SERVICE\…` también tienen DPAPI de usuario, pero la clave queda ligada a ese equipo.

**Custodia.**
- Directorio `KARDEX_GRE_CLAVES_DIR`, **distinto** de `KARDEX_GRE_SECRETOS_DIR`. Si se solapan, o si hay un `clave_maestra*` junto a los registros: `CONFIGURACION_INSEGURA`.
- ACL protegida (sin herencia) con un único ACE: la cuenta del servicio.
- En disco solo queda el blob DPAPI (`KXK1` + entorno + blob). La clave en claro no se escribe nunca.

**Sin claves nuevas en silencio.**
- `iniciar-clave` se rechaza si ya hay clave o si el almacén tiene registros (`ALMACEN_EXISTENTE_SIN_CLAVE_UTILIZABLE`).
- Ante una clave que no se puede descifrar, se restaura un respaldo (H7) o se rotan las credenciales en SUNAT. Nunca se reemplaza la clave.

**Cuándo deja de poder descifrarse la clave DPAPI:**
- se borra el perfil de la cuenta;
- un administrador restablece la contraseña de una cuenta local;
- se reinstala Windows o se mueve el disco a otro equipo;
- se usa otra cuenta.

En todos esos casos el procedimiento es el respaldo de H7.

## H2: entornos

| Entorno | Qué contiene |
|---|---|
| `ENSAYO` | Material sintético. **No es un servidor beta de SUNAT, porque no existe** (FAQ GRE18). `credenciales_para_conexion_oficial` lo rechaza siempre. |
| `PRODUCCION` | Credenciales reales, cuando se autoricen. Se niega a cargar si la instancia es de ensayo (`KARDEX_ENSAYO_RECIBO`, `KARDEX_GRE_ENSAYO_SALIDA=1` o la base sintética comprobada). |

- Cada entorno tiene su propia clave, con entropía DPAPI distinta y la letra del entorno en la cabecera.
- El entorno está en la ruta (`<raíz>/<ENTORNO>/t<org>/e<empresa>/<RUC>/`), en la cabecera de cada registro (`KXS2`, versión, entorno, huella de la clave) y en el AAD.
- El AAD también conserva organización, empresa, RUC, revisión y tipo.
- Un archivo copiado de un entorno a otro da `ENTORNO_INCORRECTO`. Si se copia a otro ámbito, da `INTEGRIDAD_CRIPTOGRAFICA`.

## H3: carga y rotación (solo el operador, en su propia terminal)

    set KARDEX_GRE_SECRETOS_DIR=D:\Kardex\gre\secretos
    set KARDEX_GRE_CLAVES_DIR=D:\Kardex\gre\claves-gre
    set KARDEX_GRE_IDENTIDAD_SERVICIO=EQUIPO\svc-kardex
    python backend\scripts\secretos_emisor_v2.py iniciar-clave --entorno PRODUCCION
    python backend\scripts\secretos_emisor_v2.py guardar --entorno PRODUCCION --tenant 1 --empresa 1 --ruc <RUC> --revision r1
    python backend\scripts\secretos_emisor_v2.py activar --entorno PRODUCCION --tenant 1 --empresa 1 --ruc <RUC> --revision r1

**Entrada:**
- Los secretos se escriben ocultos y `client_secret` y Clave SOL se confirman.
- Sin terminal interactiva: `REQUIERE_TERMINAL_INTERACTIVA`.
- Ningún argumento acepta secretos. No hay archivos de entrada.
- **Nunca** se pegan en un chat (Claude, ChatGPT u otro).

**Revisiones:**
- `guardar` crea una revisión nueva e **inactiva**. Si la revisión ya existe, responde `REVISION_EXISTENTE`.
- `activar` rota y también revierte: vuelve a activar una revisión anterior no revocada. Queda en el historial y en la auditoría.
- `revocar` es definitivo: una revisión revocada o vencida no se descifra.
- Se rechaza guardar un token (JWT o `Bearer …`) como `client_secret` o Clave SOL. Los tokens solo viven en memoria.

**Salida:** solo códigos y metadatos. `estado` no muestra secretos.

## H5: códigos

| Código | Causa |
|---|---|
| `CLAVE_MAESTRA_AUSENTE` | No hay clave en la custodia |
| `CLAVE_MAESTRA_INVALIDA` | Blob ilegible, otra cuenta u otra DPAPI |
| `CLAVE_MAESTRA_DISTINTA` | El registro se cifró con otra clave |
| `CREDENCIAL_INEXISTENTE` | La revisión o el emisor no tienen credencial |
| `CREDENCIAL_REVOCADA` / `CREDENCIAL_VENCIDA` | Revisión revocada o fuera de vigencia |
| `ENTORNO_INCORRECTO` | Entorno distinto, o PRODUCCION en una instancia de ensayo |
| `INTEGRIDAD_CRIPTOGRAFICA` | Registro, índice o respaldo alterado, o copiado a otro ámbito |
| `REVISION_EXISTENTE`, `FORMATO_DE_SECRETO_INVALIDO`, `CONFIGURACION_INSEGURA` | Errores de operación |

- Todos heredan de `ErrorConector`: el código existente sigue fallando en cerrado.
- Hacia fuera, `CustodioCredenciales` responde «Gestor de secretos no disponible».

## H4: Git

`.gitignore` añade: `**/secretos/`, `**/claves-gre/`, `**/secretos-respaldo/`, `clave_maestra*`, `*.enc`, `*.kxs2`, `*.kxbk`, `*.dpapi`, `*.pem`, `*.p8` y `**/secretos_entrada*.json`. Se mantienen `**/secrets/`, `*.key`, `*.p12` y `*.pfx`.

La comprobación con git (`v2_h4_git.py`) cubre:
- `check-ignore`;
- los nombres de los archivos rastreados;
- firmas de registro, clave, respaldo y PEM privada en los archivos rastreados, indicando solo nombres.

## H7: respaldo y recuperación

    python backend\scripts\secretos_emisor_v2.py respaldar --entorno PRODUCCION --destino E:\custodia\secretos-gre-AAAAMMDD.kxbk
    python backend\scripts\secretos_emisor_v2.py restaurar --archivo E:\custodia\secretos-gre-AAAAMMDD.kxbk --secretos-dir <vacío> --claves-dir <vacío>

**Respaldo (`.kxbk`):**
- Contiene los registros, el índice, la auditoría y la clave maestra del entorno.
- Todo va cifrado con AES-256-GCM y una clave derivada con scrypt (n=2^15) de una frase de al menos 20 caracteres.
- La frase se escribe oculta, nunca se guarda y se custodia en **otro medio** que el archivo.
- Va separado del respaldo de PostgreSQL (`deploy/scripts/backup.sh`, que no incluye secretos). Se rechaza un destino que se solape con los secretos, las claves, `KARDEX_STORAGE_ROOT` o `KARDEX_BACKUP_DIR`.
- No sobrescribe un respaldo existente y queda con ACL de un solo usuario.

**Restauración:**
- Solo en destinos vacíos.
- PRODUCCION no se restaura en una instancia de ensayo.
- La clave se vuelve a proteger con la DPAPI de la cuenta **actual**, lo que permite recuperar tras perder la identidad o reinstalar Windows.
- Se comprueba que cada registro descifra. Las revocaciones se conservan.

**Si se pierde la clave y no hay respaldo:**
1. Revocar y regenerar en SUNAT el `client_secret` de la aplicación SOL.
2. Cambiar la Clave SOL.
3. `iniciar-clave` en un almacén nuevo y vacío.
4. Cargar una revisión nueva.
5. Anotar el incidente.

El almacén ilegible se conserva sin borrar hasta decidir su destino.

**Nunca se copia a Cloudflare Pages, ni a ningún repositorio o servicio de la web pública:**
- `KARDEX_GRE_SECRETOS_DIR`, `KARDEX_GRE_CLAVES_DIR`, los archivos `*.kxs2`, `*.dpapi` y `*.kxbk`;
- `AUDITORIA.jsonl`;
- certificados `*.p12`/`*.pfx`/`*.pem`/`*.key`;
- `.env`, `JWT_SECRET_KEY`, URL de base de datos, respaldos de PostgreSQL y storage;
- recibos de ensayo y frases de respaldo.

## Pendiente fuera de esta rama

- Comprobar la DPAPI con la cuenta de servicio real: hay que crear esa cuenta de Windows, lo que exige autorización.
- Que el propietario autorice el primer respaldo real.
- Registrar este cambio como sucesor en el Gate V7, con aprobación propia.
- La prueba de token real sigue bloqueada (diagnóstico V1, §6).
