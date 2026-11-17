# Alta SUNAT GRE por empresa: integración reversible

Rama: `feat/v10-gre-company-onboarding`, creada desde `work/v10-gre-e2e` (24b04f5). Este documento **no autoriza** ejecutar nada en OWNER 5230. Cada paso necesita la autorización expresa del propietario.

## Qué agrega

| Pieza | Archivo |
|---|---|
| Servicio (custodia, certificado, series, verificación) | `backend/app/services/gre5e/configuracion_empresa.py` |
| API `/api/gre/configuracion/...` | `backend/app/api/gre_configuracion.py` (se registra en `main.py` y se mapea al módulo `gre` en `proyecto_scope.py`) |
| XML con la razón social legal | `backend/app/services/gre.py` (remitente = `razon_social`, o `nombre` si falta) |
| Pantalla Administración → Conexión SUNAT GRE | `frontend/src/pages/GreConfiguracionPage.tsx`, `api/greConfiguracion.ts`, rutas y menú |
| Soporte de plataforma (solo metadatos) | `backend/scripts/estado_gre_empresas.py` |

**No hay migraciones nuevas.** Los datos fiscales usan `empresas_gestionadas.razon_social` y `domicilio_fiscal`. Las series usan `series_gre`, con su `UNIQUE (tenant_id, empresa_id, serie)`. El historial de verificaciones y cambios va a `auditoria`, sin secretos. Los secretos van a la custodia KXBK2 existente (`ProveedorArchivoCifradoV2`), con una ruta por `(tenant, empresa, RUC, revisión)`. No hay un segundo almacén.

## Variables de entorno de la API

| Variable | Producción | DEMO / ensayo |
|---|---|---|
| `KARDEX_GRE_SECRETOS_DIR`, `KARDEX_GRE_CLAVES_DIR` | Custodia de producción, fuera del árbol del código, con ACL de la cuenta de servicio | Custodia propia de la instancia |
| `KARDEX_GRE_ENTORNO` | `PRODUCCION` | `ENSAYO` (obligatorio; si no, la API responde 409) |
| `KARDEX_GRE_IDENTIDAD_SERVICIO` | SID de la cuenta de servicio (obligatorio) | — |
| `KARDEX_GRE_VERIFICACION_REAL` | Sin definir por defecto. Con `1`, el botón "Verificar conexión" pide **solo un token** a SUNAT, después de la confirmación del administrador | Ignorada: en DEMO o ensayo siempre se usa el simulador local |

La clave maestra de producción **nunca** se crea sola. Si falta, la API responde 409, y el operador la inicializa con la herramienta de custodia ya revisada (`ClaveMaestraDpapi.crear`). La interfaz de proveedor es cualquier objeto de clave con `entorno`, así que la custodia no depende del perfil de ACER: depende de la identidad de servicio configurada.

Obtener un token **no** habilita la emisión real. La emisión sigue dependiendo de `KARDEX_GRE_OFICIAL_CONFIG` y de su habilitación, tal como describe `GRE_OPERACION_REAL.md`.

## Integración (en la copia aislada primero, nunca directamente en OWNER)

1. Hacer `git fsck` y verificar el commit de la rama.
2. Generar el paquete de código y el build web desde ese commit.
3. Detener solo la API de la instancia de destino.
4. Reemplazar el código por renombrado atómico (`codigo.nuevo` → `codigo`) y conservar el anterior como `codigo.previo`.
5. Definir las variables de la tabla anterior. En producción, `KARDEX_GRE_VERIFICACION_REAL` queda **sin definir** hasta tener la autorización.
6. Iniciar la API y comprobar estas tres cosas:
   - `GET /api/gre/configuracion/empresas` responde 200 a un ADMIN y 403 a un proveedor;
   - `scripts/estado_gre_empresas.py` lista las empresas sin descifrar nada;
   - la revisión de Alembic **no cambió**, porque no hay migraciones.

## Reversión

1. Detener la API y restaurar `codigo.previo`. Como no hay cambio de esquema, no hace falta `downgrade`.
2. Las revisiones guardadas en la custodia no se borran: el código anterior simplemente no las lee. Si se vuelve a integrar, siguen disponibles. Una revisión revocada no se puede reactivar.
3. Las series creadas desde la pantalla quedan en `series_gre` (sin números consumidos). Se pueden desactivar desde la pantalla; no se borran, porque son históricas.

## Evidencia de esta rama

- Pruebas unitarias: `tests/test_gre_configuracion_unidad.py`.
- Pruebas multiempresa y multitenant en PostgreSQL desechable: `tests/test_gre_configuracion_empresas.py`, con `.kardex-ai/tools/gre_e2e/run_e2e_gre.py`.
- E2E de navegador contra la instancia DEMO, con dos empresas ficticias y certificados de prueba separados por empresa: `C:\Users\ACER\KardexGRE-DEMO\herramientas\e2e_onboarding.cjs`.
