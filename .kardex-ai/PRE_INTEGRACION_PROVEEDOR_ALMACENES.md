# Pre-integración: proveedor y configuración interna de almacenes

Estado: **corrección aplicada en rama aislada**, sin push ni merge.
- Rama: `fix/pre-integracion-proveedor-almacenes`, sobre `740155b`.
- Worktree: `D:/KardexFixSecProveedor`.
- El candidato `740155b` (UAT-010B) queda intacto.

## 1. Hallazgo

En el ensayo de consolidación (30/31), la cuenta `PROVEEDOR` recibía 200 en dos rutas:
- `GET /api/almacenes/operativos`: identificador, código y nombre de los almacenes operativos de su organización, por función.
- `GET /api/almacenes/modulos`: qué módulos tiene contratados su organización.

## 2. Análisis

**Aislamiento entre organizaciones: correcto, sin cambios.** `obtener_usuario_actual` vincula la sesión a la organización del usuario (`configurar_scope_proyectos`), y `almacenes` está en `EMPRESARIAL_ROOTS`. Aunque `almacen_por_rol` no filtra por organización, el ORM añade `tenant_id` a la consulta.
- Comprobado con dos organizaciones: cada cuenta ve solo lo suyo y ninguna respuesta contiene identificadores de la otra.

**Exposición al proveedor: contraria al contrato.**
- `requerir_permiso` (`core/dependencies.py`) y `contexto_operativo_verificado` (`services/proyecto_scope.py`) establecen que la identidad externa del proveedor no opera rutas internas; su portal tiene una dependencia propia.
- Estas dos rutas solo exigían sesión, sin permiso, y quedaban fuera de esa regla.
- El portal (`PortalProveedor.tsx`, ruta protegida para `PROVEEDOR`) solo usa `/api/proveedor/*`. Ninguna función del proveedor necesita estos datos.
- Los consumidores reales son internos:
  - `/operativos`: Entregas, Inventario físico y el aviso de ajustes;
  - `/modulos`: el menú común y Pagos de órdenes.
- El código es idéntico en `e626ab2`: el defecto es anterior a las UAT.

**Severidad: baja.**
- Expone metadatos de la propia organización.
- No expone existencias, costos, movimientos ni datos de otras empresas.

**Se conservan para el proveedor:**
- las rutas `*/capacidades` y `/api/gre-simulada/capacidad`: solo informan de su propia sesión y todas devuelven `false`;
- `/api/estado`, la comprobación de salud del servicio.

## 3. Corrección mínima (`backend/app/api/almacenes.py`)

- **`usuario_interno`:** nueva dependencia que reutiliza `obtener_usuario_actual` y `resolver_rol_efectivo`.
  - Una identidad inválida recibe 403, como en `requerir_roles`.
  - El rol `PROVEEDOR` recibe 403.
  - Los demás roles pasan sin cambios: no se fija una lista de roles internos, porque los roles son configurables por organización.
- **Rutas:** solo `/operativos` y `/modulos` pasan a usarla.
- **Sin cambios:** frontend, permisos, datos ni migraciones.

## 4. Contrato sucesor

`kardex_v10_1_successor_contract.py` sigue `CANDIDATO`, inactivo y sin gate.
- **Invariante nueva:** `PROVEEDOR_LEE_CONFIGURACION_INTERNA`.
- **Controles negativos nuevos:**
  - `proveedor_lee_operativos`: la ruta vuelve a `obtener_usuario_actual`;
  - `proveedor_no_excluido`: la condición deja de excluir al proveedor.
- **Ensayo en memoria antes de sellar:** solo `almacenes.py` es nuevo en el sello; invariantes PASS y **193/193**.
- **Sellado con `sellar`:** 165 archivos. **Validación posterior:** código 0, invariantes V10 PASS, **193/193**.

## 5. Pruebas

**Instancia:** `DEV_SEC_PROVEEDOR` (`D:/KardexDevSecProveedor`), 100 % sintética.
- Clúster nuevo con `initdb` en el puerto 55821.
- Organización A: semilla aprobada de UAT-010B.
- Organización B: área, roles ADMIN/ALMACEN/PROVEEDOR con las concesiones GLOBAL de los roles homónimos de A, almacenes propios, módulos distintos y un proveedor propio.
- Dos API sobre la misma base: 8151 con `740155b` y 8152 con la rama.

| Prueba (`prueba_sec.py`) | Resultado |
|---|---|
| Matriz: `740155b` da 200 al proveedor de A y de B; la rama da 403; las 9 cuentas internas, 200; sin sesión y token falso, 401 | PASS |
| Contenido: cada cuenta interna ve solo sus almacenes (A: `ALM-GEN`/`ALM-EPP`; B: `B-CENTRAL`/`B-BOTIQUIN`) y sus módulos | PASS |
| Respuestas internas byte a byte iguales a las de `740155b` | PASS |
| Barrido de 73 rutas GET × 11 cuentas × 2 API: solo cambian las 4 celdas del proveedor; sin 5xx | PASS |
| Aislamiento: ninguna respuesta 200 contiene identificadores de la otra organización | PASS |
| Caso 30/31 repetido: fuera de su portal, al proveedor solo le quedan las capacidades (todas `false`), `/` y `/api/estado` | PASS |
| Requerimientos, Stock, Compras, Entregas (simulación) y GRE: igual que `740155b` | PASS |
| GRE: sin despacho real ni SUNAT. Con dos organizaciones, el ensayo de GRE queda cerrado por diseño (el recibo se niega) | PASS |
| Existencias, lotes, movimientos, consumos FIFO, permisos, roles, usuarios, almacenes y módulos sin cambios durante las pruebas | PASS |
| Red auditada solo local | PASS |

**Total: 16/16.**

**Otras comprobaciones:**
- **Gate V6:** FAIL `OFFICIAL_SUCCESSOR_SOURCE_CHANGED: gre5e/outbox_pg.py`, idéntico en `740155b` y en la rama. El gate se detiene en el primer error.
- **`test_permission_route_batch_v1`:**
  - las 2 pruebas estáticas pasan con ambos códigos, entre ellas la guarda especial del proveedor;
  - las otras 19 quedan sin ejecutar por el arnés de red (`TEST_EGRESS_DENIED`), con el mismo resultado en ambos.

## 6. Pendiente

- Regresión global y suites `pytest` que necesitan su entorno (arnés MT-10 o datos de la instalación principal).
- Gate V6 preexistente.
- UI-02, fuera de esta tarea.
- Integrar en OWNER requiere autorización expresa.
