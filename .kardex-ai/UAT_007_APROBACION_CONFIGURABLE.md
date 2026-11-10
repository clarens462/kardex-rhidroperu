# UAT-007 — Aprobación interna configurable por empresa

Estado: **CANDIDATO en rama de revisión** `feat/uat-007-aprobacion-configurable` (sobre `dc6c383`, UAT-001..005). No integrado en OWNER_UAT, master, DEMO, piloto, QA ni principal.

## Qué decide la política

La **aprobación interna** es un control de la organización. **No es la aceptación de SUNAT**, no la sustituye y no se confunde con ella en pantalla, API, base ni auditoría.

| Política | Valor | Efecto en la salida con GRE simulada |
|---|---|---|
| Aprobación obligatoria | `APROBACION_OBLIGATORIA` | Predeterminada (también sin fila). Quien emite no aprueba; aprueba un ADMIN distinto; quien aprobó no ejecuta la salida (segregación de UAT-004 intacta). |
| Sin aprobación interna adicional | `SIN_APROBACION_ADICIONAL` | Solo se registra y solo rige en una instalación sintética autorizada (recibo firmado del simulador vigente). El usuario con `movimientos.entregas.crear` confirma la salida tras la aceptación simulada. |

En ambos modos se siguen exigiendo: guardián firmado y sin red, aceptación simulada, correspondencia proyecto/fecha/materiales, permisos, stock y FIFO por la vía única `POST /api/entregas`, idempotencia, aislamiento por organización, bloqueos tributarios (`DESPACHO_REAL_AUTORIZADO`, `MODO_REAL_HABILITABLE` y `EXCEPCIONES_VALIDADAS` cerrados) y auditoría.

Fuera de la instancia autorizada (copia restaurada, recibo alterado o vencido, otra base u otra instancia) una fila `SIN_APROBACION_ADICIONAL` **no tiene efecto**: el servidor aplica la obligatoria, y la pantalla lo indica.

## Dónde vive

- Tabla `politicas_aprobacion_entrega` (migración aditiva `b8c9d0e1f2a3`): **solo se agrega**. Cada cambio es una versión con política anterior y nueva, ámbito, motivo, quién la estableció, responsable y fecha de vigencia. Los disparadores impiden editar o borrar, saltarse versiones, falsear la política anterior o usar usuarios de otra organización. Sin filas: obligatoria (no se inventa historial).
- Instantáneas inmutables `politica_aprobacion` + `politica_version` en `gre_simuladas` (al emitir) y en `entrega_operaciones` (al registrar la salida). Nulas en los registros anteriores a UAT-007, que se tratan como obligatoria.
- Servicio `app/services/politica_aprobacion.py`; API `GET|PUT /api/configuracion/entregas/politica-aprobacion`; pantalla **Administración → Configuración de entregas** (`/administracion/entregas`).
- Sin variables de entorno ni archivos `.env`: la política es por organización y la organización sale siempre de la sesión (el cuerpo rechaza campos extra).

## Autoridad (sin permisos nuevos)

- Leer la configuración: rol ADMIN de la organización.
- Cambiarla: la misma autoridad compuesta del perfil empresarial: rol ADMIN **y** `tenant.perfil.editar` con alcance restringido a la organización (`tenant_profile._puede_editar`). El catálogo sigue en 139 permisos y no se crean asignaciones.
- El cambio exige confirmación explícita (`confirmo: true`), versión esperada (concurrencia), motivo de 10 a 500 caracteres, responsable ADMIN activo de la organización y clave de idempotencia.
- La ruta está bajo el aislamiento empresarial (`proyecto_scope`, como `gre_simulada`); la lista de exenciones de `dependencies.py` no cambia.

## Reglas ante un cambio de política

1. Cada GRE simulada guarda la política efectiva al emitirse.
2. Al aprobar y al confirmar la salida rige **la más estricta** entre esa instantánea y la política efectiva actual:
   - pasar a «sin aprobación» no libera operaciones emitidas antes (siguen pidiendo aprobación);
   - volver a «obligatoria» hace que las GRE emitidas en modo B y aún sin salida pidan aprobación.
3. Nada se aprueba automáticamente. Las aprobaciones históricas no cambian (disparador de UAT-004 más el de UAT-007).
4. Una salida ya registrada o en cola de inventario conserva la política con la que se evaluó; no se reevalúa.
5. Con la política vigente sin exigir aprobación, `POST /api/gre-simulada/{id}/aprobar` responde 409: no se registran aprobaciones innecesarias.

## Estados de la GRE simulada (corrección UAT-006)

El servidor deriva una sola etapa (`flujo`) del estado persistido; la pantalla muestra ese texto en el panel y en el aviso rojo, y nunca pide un paso que ya consta como hecho:

| Etapa | Texto |
|---|---|
| `PENDIENTE_RESPUESTA` | GRE pendiente de respuesta simulada (con variante tras un error técnico simulado). |
| `RECHAZADA` | GRE rechazada en simulación: no sustenta la salida. |
| `PENDIENTE_APROBACION` | GRE aceptada en simulación. Pendiente de aprobación del responsable. |
| `LISTA_PARA_SALIDA` | … aprobada internamente por X. Lista para salida de ensayo. / Documento validado. Puede confirmar la salida de ensayo si dispone del permiso correspondiente. |
| `SALIDA_EN_COLA` | Salida sintética registrada en la cola de inventario. |
| `SALIDA_REGISTRADA` | Salida sintética registrada (movimiento #N). |

## Alcance y otras aprobaciones (sin cambios)

Revisadas y **no modificadas**; cada una sigue con su propia regla:

| Módulo | Aprobación actual |
|---|---|
| GRE externa (`gre_externa.aprobar_salida`) | Responsable designado en la habilitación tributaria vigente; quien registró no aprueba, quien aprobó no ejecuta. Es un control tributario: el modo B no se aplica. |
| Órdenes de compra (`orden_compra`, `ordenes_compra.aprobar`) | Permiso de aprobación propio. |
| Cotizaciones y pagos (`cotizacion`, `cotizaciones.aprobar_pago`) | Permiso de aprobación de pago propio. |
| EPP: inspección y reintegro (`devolucion_epp`) | `inspecciones.crear` y `reposiciones.crear` independientes. |
| Onboarding de productos | Su propio flujo de autorización. |

## Arquitectura extensible (no implementada)

Para hacer configurable otra aprobación más adelante:

1. Añadir una columna `ambito_operacion` (p. ej. `ENTREGA_GRE_SIMULADA`, `ORDEN_COMPRA`) a la tabla de políticas o crear una tabla hermana con el mismo disparador de solo-agregar; la clave única pasaría a `(tenant_id, ambito_operacion, version)`.
2. Reutilizar `efectiva()` / `requiere_aprobacion()` parametrizadas por ámbito, con la regla «la más estricta» y la instantánea en la entidad del módulo.
3. Cada ámbito declara qué controles **nunca** dependen de la política (permisos, stock, montos, tributario) y su propio gate de habilitación real.
4. Una política que relaje un control solo se habilita para operaciones reales tras una evaluación de riesgos y autorización del propietario en un gate futuro.

## Lo que no hace

No habilita `MODO_REAL_HABILITABLE` ni `DESPACHO_REAL_AUTORIZADO`, no contacta SUNAT, no convierte una GRE simulada en oficial, no modifica el gate oficial V6 ni el recibo firmado de ensayo, y no migra OWNER_UAT ni instalaciones persistentes.

## Incorporación y reversión

- Incorporar: revisión del propietario → integrar la rama en la línea de V10 → `alembic upgrade` (aditiva, sin datos) → la organización queda en «obligatoria», idéntica a UAT-005.
- Revertir código: volver al commit anterior; la columna nula y la tabla vacía no afectan al código de UAT-005.
- Revertir esquema: `alembic downgrade b6c7d8e9f0a1` solo **antes** de registrar políticas (borra el historial). Con datos, revertir es restaurar el respaldo previo (`pre_uat007.dump` en la instancia de revisión).
