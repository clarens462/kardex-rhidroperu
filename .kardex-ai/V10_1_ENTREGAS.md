# V10.1: salida con GRE externa en ensayo y corrección de CONSULTA

Rama local `work/v10-entregas-gre-externa`, derivada de `integration/kardex-v10` en `0223e2e`. **No activa V10.** Operar con `git -c core.autocrlf=false`.

## Salida con GRE externa

Entregas V2 permite elegir una GRE `VERIFICADA_MANUAL`. La GRE trae proyecto, fecha y materiales, que quedan bloqueados porque el servidor exige que coincidan. La confirmación usa `POST /api/entregas` con `gre_externa_id`: la misma ruta, clave de idempotencia, FIFO y auditoría de siempre. Sin rutas nuevas y sin guía interna.

## Quién habilita el ensayo

Un solo guardián, `backend/app/services/instancia_ensayo.py`, para **todas** las vías que mueven stock en ensayo: excepción, GRE sintética, GRE externa y salida en cola al cerrar inventario. Se evalúa en backend, justo antes de operar. Exige a la vez:

1. `KARDEX_GRE_ENSAYO_SALIDA=1` (la GRE externa, además, `KARDEX_GRE_EXTERNA_ENSAYO=1`).
2. `KARDEX_ENSAYO_RECIBO`: recibo local firmado con el `JWT_SECRET_KEY` de esa instalación, con `datos=SINTETICOS` y `desechable=true`.
3. El recibo coincide con `system_identifier`, base y **única** organización, leídos de la conexión del servidor.

Falla cerrado. Cada rechazo se audita como `RECHAZAR_SALIDA_ENSAYO` en transacción propia, con su causa; la respuesta no revela la causa. El navegador no interviene. Crear un recibo: `backend/scripts/recibo_ensayo.py`.

Un recibo solo habilita modos rotulados de ensayo: no sustituye una CDR ni autoriza despachos. `DESPACHO_REAL_AUTORIZADO` sigue en `False` y `EXCEPCIONES_VALIDADAS` vacío.

**Consecuencia para suites:** cualquier ejecutor que use la variable debe pasar `KARDEX_ENSAYO_RECIBO`. Una base de pruebas con dos organizaciones cierra el ensayo por diseño.

**Límite:** quien tenga el secreto del servidor y acceso a él puede firmar un recibo falso. El guardián evita accidentes, no a un operador malicioso.

## Vía heredada cerrada

`KARDEX_ENTREGA_LEGADO` ya no existe en el código. `POST /api/entregas` con documento propio responde siempre 422, con cualquier configuración. Los documentos históricos se siguen consultando y se anulan por la ruta oficial.

**Transición:** una salida heredada que ya estuviera en la cola de inventario antes de actualizar se sigue aplicando al cerrar, porque se autorizó entonces y no es una salida nueva. Conviene vaciar esa cola antes de migrar una instalación. Un cliente que dependiera de esta vía queda sin salida documental hasta contar con GRE oficial o con una excepción validada en `EXCEPCIONES_VALIDADAS`.

## Integridad tras anular

`validar_integridad_kardex` cuenta para el saldo solo los consumos de movimientos vigentes; los consumos anulados se conservan como historia. El lote de un ingreso anulado debe estar en cero. Cualquier otra diferencia sigue bloqueando el cierre.

La anulación genérica de Movimientos usa la reversión oficial para entregas, busca el stock en el almacén del movimiento, bloquea la fila y repone lotes en ajustes negativos.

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
| `aceptacion_ensayo_v10.py` | Matriz de cierre de vías sobre copias desechables, incluido un clon en otro clúster |
| `aceptacion_integridad_v10.py` | Integridad tras anular, cierre de inventario y vía heredada |
| `preparar_regresion_v10.py`, `correr_regresion_v10.sh`, `foco_v10.sh`, `ab_v10.py`, `foco_legado_pytest.py` | Regresiones históricas bajo el nuevo contrato: sobre copias, adaptador o plugin, con los originales intactos |

**No revertir con downgrade.** El procedimiento es restaurar copia.

## Pendiente

- Inconsistencia visual: solo Entregas usa V2. Registrada como trabajo pendiente, sin rediseño.
- Decisión tributaria antes de cualquier despacho real.
