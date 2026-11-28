# Estado de seguridad

**Veredicto: candidata instalable. NO declarada apta para producción en Internet.** Puede usarse en un equipo local
(los tres servicios escuchan solo en 127.0.0.1) y como DEMO con datos ficticios. Antes de exponer Kardex a Internet o
de operar GRE real deben cerrarse los puntos de la sección «Pendientes».

## Controles vigentes

| Control | Dónde |
| --- | --- |
| Secretos generados por instalación (aleatorios), fuera de Git, nunca en argumentos, salida ni registros | `kardex_windows.py`, `deploy/cloud-demo/scripts/instalar.sh` |
| PostgreSQL con SCRAM, solo loopback; la API usa `kardex_app` sin superusuario; roles GRE separados y RLS en la persistencia GRE | `BASE_DE_DATOS.md`, `deploy/sql/ROLES_PRESTEP.sql` |
| Instalador que verifica la identidad exacta del servidor y se niega a tocar una base no vacía | `backend/scripts/instalar_cliente.py`, `migrations/installation_mode.py` |
| Aislamiento por organización y permisos con alcance por almacén/obra; seis roles con matriz aprobada | `backend/app/core`, compuertas en `.kardex-ai/tools` |
| Límite de inicio de sesión por IP, contraseña temporal de 24 h y una sola sesión, sin CORS, documentación de la API oculta | variables `KARDEX_*` de los instaladores |
| GRE DEMO solo por entorno del servidor + recibo de ensayo firmado y ligado al clúster; emisión real desactivada | `gre5e/demo.py`, `instancia_ensayo.py` |
| Custodia de credenciales GRE con DPAPI (Windows) o envoltura AES-GCM solo en DEMO | `gre5e/custodia_clave_*.py` |
| En Docker: API sin salida a Internet, contenedores de solo lectura, sin capacidades, imágenes fijadas por digest | `deploy/cloud-demo/compose.yaml` |
| Contratos que sellan archivos críticos por SHA-256 | `.kardex-ai/tools/*_contract.py` |
| Lanzador Windows que no cierra procesos ajenos ni inicia duplicados | `instalacion/windows/kardex_windows.py` |

## Pendientes (bloquean la declaración de producción)

### 1. Auditoría de seguridad Cloudflare de RC2 (99b35ee)

Auditoría con metodología Cloudflare, perfil *quick* (registro local `D:\KardexSecurityAudit\cloud-rc2-01`, no modificado).
Resultado: **3 candidatos en `needs_validation`, 0 confirmados, 0 rechazados**; la ejecución dinámica quedó bloqueada por
falta de sandbox y una relectura independiente de GRE quedó incompleta.

| # | Candidato | Condición por resolver | Impacto demostrado |
| --- | --- | --- | --- |
| 1 | **Stock residual tras degradar un rol**: las concesiones personales `stock.ver` por almacén pueden seguir activas tras bajar de ADMIN/HSE | Distinguir concesiones automáticas revocables de autorizaciones explícitas legítimas; política aprobada de revocación | Ninguno por ejecución |
| 2 | **Estado del simulador GRE DEMO compartido por RUC entre organizaciones**: una organización podría elegir el resultado simulado de otra con el mismo RUC y número de guía | Que dos preparaciones sean alcanzables pese al control de firma por organización | Ninguno; solo filas DEMO no oficiales, sin salida de stock |
| 3 | **Procedencia de un respaldo externo**: la recuperación no prueba que el paquete provenga de esta instalación | Escritor externo con la clave pública y sin autenticación independiente | Ninguno por ejecución |

Áreas **bloqueadas** (revisión de fuente hecha, efecto no verificado): *autorización en servicios* (equivalencia efectiva
de los seis roles en tiempo de ejecución) y *funciones de almacenes* (efecto y procedencia de concesiones al cambiar la
función de un almacén).

### 2. Compuerta de autorización v6

`authorization_gate_v6_active.py validate-state --static-only --negative-controls` → **FAIL**
`OFFICIAL_SUCCESSOR_SOURCE_CHANGED: backend/app/services/gre5e/outbox_pg.py`. Preexistente en RC2 e **idéntico en OWNER
2e5296c** (registrado en `deploy/cloud-demo/RELEASE_RC.md`); esta consolidación no toca ese archivo. Requiere recertificar
el sucesor GRE oficial o registrar un sucesor aprobado.

### 3. Contrato sucesor Cloud

`kardex_v10_cloud_successor_contract.py validar --negative-controls` → `PROPUESTA_VALIDA` (102 archivos, 11 invariantes,
84 evidencias verificadas, 11/11 controles negativos detectados) con **certificación PENDIENTE**: ningún archivo queda
aprobado hasta que el propietario la certifique.

### 4. Trabajo de seguridad no integrado

Protegido en `D:\Ganvexa\Respaldos\00-proteccion-inicial-20261128\git` y fuera de esta versión: corrección GRE KXBK2
F1-F4, propuesta de restauración atómica KXBK2, prototipo de compuerta V7 (inactivo) y pruebas de recuperación
multiorganización. Deben revisarse en tareas propias.

### 5. Otros

- La web local se sirve con `vite preview` en 127.0.0.1, sin TLS: adecuado para uso en el mismo equipo, no para red ni
  Internet (para eso: Caddy con HTTPS de `deploy/`).
- La Cloud DEMO no se ha probado todavía en un Linux real.
- La restauración en un segundo equipo está documentada pero no ensayada.
- GRE real: requiere `deploy/GRE_OFICIAL_CHECKLIST.md`, habilitación separada y aprobación del propietario; no se activa
  en ninguna instalación.

## Pruebas de la consolidación

Ejecutadas el 28-11-2026 en Windows 11 (Python 3.14.7, Node 26.13.1, PostgreSQL 18). Resultados en
`D:\Ganvexa\Logs\pruebas`.

| Prueba | Resultado |
| --- | --- |
| **A. Instalación existente**: arranque de la base RC2 copiada en frío a `D:\Ganvexa\Datos` | PASS. 100 tablas; frente al volcado previo al corte solo cambia `auditoria` (+19, los inicios de sesión de las pruebas). Web idéntica byte a byte a la que se usaba (compilación reproducible) |
| Prueba de humo en ambas organizaciones y 9 usuarios de 6 roles | PASS (25 rutas por módulo + integridad del kardex OK) |
| Navegador (E2E de solo lectura) sobre la instalación conservada | 8/8 PASS, sin errores de JavaScript |
| Abrir con todo funcionando (sin duplicados) | PASS: una sola API y una sola web |
| **B. Instalación completamente nueva** desde un clon limpio, base vacía desechable | PASS: 0 productos, movimientos, compras, proveedores, stock, guías y obras; solo registros técnicos, la organización escrita y su administrador |
| Uso desde cero por la API (usuarios por rol, segunda empresa, obras, maestros, requerimiento → cotización → orden → aprobación → recepción → pago, stock FIFO, EPP, devolución) | 95/96 PASS. El único rechazo es correcto: una salida sin GRE «de ensayo» que el perfil EMPRESA bloquea por validación tributaria |
| Integridad del kardex tras el uso | OK (0 problemas) |
| Reanudación tras una instalación interrumpida | PASS (encontró y corrigió un defecto real: base migrada sin organización) |
| **C. GRE DEMO** de extremo a extremo en una instalación DEMO nueva: navegación, alta SUNAT DEMO de dos empresas, GRE de cada empresa | 8 + 37 + 16 + 16 = 77/77 PASS; cola GRE: 2 guías simuladas, **0 oficiales** |
| Roles: lo que no deben poder hacer CONSULTA, PROVEEDOR, ALMACÉN, HSE y un visitante sin sesión | 7/7 PASS (403/401) |
| **D. Persistencia** detener → iniciar (instalación conservada y nueva) | PASS: conteos idénticos |
| Respaldo + verificación por restauración temporal (instalación conservada) | PASS: 100 tablas, 1 713 filas iguales; base temporal eliminada |
| Restauración no destructiva (instalación nueva) | PASS: base nueva con conteos iguales; la anterior conservada |
| **E. Actualización** del código por Git con datos de uso | PASS: avance rápido aplicado, conteos idénticos |
| Salvaguarda de migraciones en `actualizar` | PASS: se niega y no cambia código ni base |
| **F.** Dependencias, migraciones y archivos necesarios incluidos | PASS: el clon limpio de la rama instala y funciona sin nada externo (salvo el paquete XSD de SUNAT para GRE DEMO, que se indica con `--bundle`) |
| **G.** Sin secretos, `pgdata`, respaldos ni certificados en los cambios de la rama | PASS (ver la revisión de la PR) |
| Contrato sucesor Cloud | `PROPUESTA_VALIDA`, certificación pendiente |
| Compuerta v6 | FAIL preexistente (ver arriba) |

### No ejecutadas (H)

| Prueba | Motivo |
| --- | --- |
| Instalación Docker/Linux en un VPS real | No hay Linux/Docker en este equipo y contratar o usar un VPS requiere autorización |
| Instalación de requisitos con `winget` en un Windows sin Python/Node/PostgreSQL | El equipo ya los tiene; no se desinstalaron para no alterar otras instalaciones (OWNER) |
| Restauración en un segundo equipo | No hay segundo equipo disponible |
| Validación dinámica de los 3 candidatos de la auditoría | Requiere sandbox aislado (bloqueo registrado en la propia auditoría) |
| Suite completa de pruebas históricas del backend | No forma parte del alcance (no se modificó código de producto); sus resultados certificados están en `.kardex-ai` |
