# V10.1: salida con GRE externa en ensayo y corrección de CONSULTA

Rama local `work/v10-entregas-gre-externa`, derivada de `integration/kardex-v10` en `0223e2e`. **No activa V10.** Operar con `git -c core.autocrlf=false`.

## Salida con GRE externa

Entregas V2 permite elegir una GRE `VERIFICADA_MANUAL`. La GRE trae proyecto, fecha y materiales, que quedan bloqueados porque el servidor exige que coincidan. La confirmación usa `POST /api/entregas` con `gre_externa_id`: la misma ruta, clave de idempotencia, FIFO y auditoría de siempre. Sin rutas nuevas y sin guía interna.

## Quién habilita el ensayo

Solo el servidor, y con tres condiciones a la vez:

1. `KARDEX_GRE_ENSAYO_SALIDA=1` y `KARDEX_GRE_EXTERNA_ENSAYO=1`.
2. `KARDEX_ENSAYO_RECIBO`: archivo local con `datos=SINTETICOS`.
3. El recibo coincide con el `system_identifier` del clúster, la base y la **única** organización conectadas.

Falla cerrado. Una copia restaurada cambia de clúster; un clon con otra organización no coincide. El navegador no interviene: `salida_ensayo_disponible` es solo informativo y el servidor vuelve a comprobar al confirmar.

`DESPACHO_REAL_AUTORIZADO` sigue en `False`.

**Límite:** el recibo protege contra errores, no contra un operador con acceso al servidor que lo falsifique a propósito para una base sintética.

**Fuera de este cambio:** `KARDEX_GRE_ENSAYO_SALIDA` sola sigue habilitando las rutas de ensayo anteriores (excepción y GRE sintética), sin recibo. No debe definirse en una instalación con datos reales.

## CONSULTA

`sincronizar_lectura_stock` no concede lectura de stock a CONSULTA en organizaciones con módulos separados; una organización anterior puede conservar sus concesiones. Por eso el menú sigue la **capacidad efectiva** (`GET /api/stock/almacenes`), no el rol, y no se concedió ningún permiso.

El 403 describe la causa real (`motivo_bloqueo_endpoint`). El texto de "aislamiento empresarial" se conserva solo para una organización sin módulo de almacén, como exige `test_authorization_architecture`.

## Contratos

`kardex_v10_1_successor_contract.py`, estado `CANDIDATO`, `gate_activo: false`. Declara los archivos cambiados y exige que el resto de lo sellado siga byte a byte.

- `KARDEX_V10_INTEGRATION_SUCCESSOR_V1` falla en esta rama a propósito (`ARCHIVO_ALTERADO`). Sus invariantes de V9 y V10 sí se ejecutan y pasan.
- El gate V6 sigue siendo el activo y sigue fallando en la rama. Activar requiere autorización independiente.

## Ensayos

Scripts en `.kardex-ai/tools/v10_1_ensayo/`. Rutas fijas a la instancia desechable `D:/KardexV10Local`.

| Script | Qué hace |
|---|---|
| `aceptacion_salida_v10.py` | API sobre una copia de la base sintética |
| `verificar_salida_ui_v10.py` | Navegador, 1440 y 375 |
| `previo_piloto_v10.py` | Metadatos e integridad del respaldo, sin restaurar |
| `ensayo_piloto_v10.py` | Cadena V10 sobre copia del respaldo del piloto. Solo imprime estados y conteos; elimina clúster, copia y logs |

**No revertir con downgrade.** El procedimiento es restaurar copia.

## Pendiente

- Inconsistencia visual: solo Entregas usa V2. Registrada como trabajo pendiente, sin rediseño.
- Decisión tributaria antes de cualquier despacho real.
