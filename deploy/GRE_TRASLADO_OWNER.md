# Traslado de Kardex V10 con GRE a OWNER 5230 — procedimiento mínimo y reversible (NO EJECUTADO)

Requiere autorización expresa del propietario. Nada de esto se ha aplicado a OWNER 5230.

## Qué cambia
- **Código servido:** de `e626ab2` (worktree `D:\KardexIntegracionV10`, rama `work/v10-consolidacion`) al commit verificado de
  `work/v10-gre-e2e`. Esto incluye los 53 commits del candidato V10 aprobado (`84d521c`: UAT-004 a UAT-010B, layout,
  proveedor) más la custodia KXBK2 y GRE. GRE por sí misma no añade migraciones.
- **Base de datos:** 6 migraciones aditivas, `a0b1c2d3e4f5 → d1e2f3a4b5c6` (UAT-004, 005, 007, 008, 010 y 010B).
- **Ensayo realizado** (`.kardex-ai/tools/gre_e2e/ensayo_owner.py`) sobre una copia desechable de la copia en frío de OWNER
  del 2026-11-13. El clúster es el de OWNER (identificador 7706184653953461596).
  - Resultados: subida a la cabeza con los datos de negocio idénticos (más 1 evento de auditoría de la migración); API con GRE
    y compras en 200; bajada a `a0b1c2d3e4f5` con los datos idénticos.
  - Ni OWNER ni sus respaldos se tocaron.
- **Modo de GRE en OWNER:** OWNER es una instancia de ENSAYO (recibo firmado y `KARDEX_GRE_ENSAYO_SALIDA=1`). Con la rama, una
  instancia de ensayo **no puede** abrir el adaptador oficial: la configuración oficial, la custodia y el transporte se niegan.
  En OWNER, GRE funciona en modo **DEMO** (simulador local). La emisión real se hará en una instalación de producción, no en OWNER.

## Pasos (en la consola del propietario, con OWNER detenido)
1. `DETENER_KARDEX_PRUEBA.ps1`; `ESTADO_KARDEX_PRUEBA.ps1` debe indicar todo detenido.
2. Respaldo: `RESPALDAR_KARDEX_PRUEBA.ps1 antes-gre` y `RESTAURAR_KARDEX_PRUEBA.ps1 -Verificar` (debe dar PASS). Copia
   adicional de `herramientas\uat.py` como `uat.py.antes-gre`.
3. Código: traer la rama al repositorio principal **sin tocar** `D:\KardexIntegracionV10`:
   `git -C D:\proyectos\kardex-rhidroperu fetch D:\KardexGreE2E\repo work/v10-gre-e2e:work/v10-gre-e2e` y después
   `git -C D:\proyectos\kardex-rhidroperu worktree add D:\KardexOwnerV10GRE work/v10-gre-e2e`. Para las dependencias del
   frontend, enlazar `frontend\node_modules` al del repositorio principal (mismo `package-lock.json`).
4. En `herramientas\uat.py`: `WT = Path('D:/KardexOwnerV10GRE')`, `RAMA = 'work/v10-gre-e2e'`, `SOURCE_CODE_HEAD = <commit>`;
   en `env_api` añadir `KARDEX_GRE_MODO='DEMO'`, `KARDEX_GRE_DEMO_DIR=str(RAIZ/'gre-demo')`,
   `KARDEX_GRE_PREPARACION_DIR=str(RAIZ/'gre-material')` y `KARDEX_GRE_WORKER_URL` (login del paso 6, leído por DPAPI).
   Actualizar `vite.uat.config.mjs` con la nueva raíz.
5. Migración, como `actualizar_a_uat010.py`: `pg_dump` previo y `alembic upgrade head` en una sola transacción con el
   superusuario de OWNER. Comprobar que `alembic_version` queda en `d1e2f3a4b5c6`.
6. GRE:
   - Activar el módulo `gre` con `modulos_organizacion.cambiar_modulo` (operador y motivo).
   - Crear el login `gre_official_worker` limitado a `gre5e_worker_scope` (tenant/empresa de OWNER).
   - Crear el material DEMO: copia del bundle XSD y un certificado sintético para el RUC ficticio de OWNER (20999999906).
   - Crear la serie DEMO (por ejemplo `TDEM`) desde la interfaz.
   - Todo esto es igual a lo que hace `instancia_demo.py`, que ya está probado.
7. `INICIAR_KARDEX_PRUEBA.ps1`, iniciar sesión y recorrer Entregas → GRE → simular envío → consultar → descargar.

## Reversión (probada en la copia)
`DETENER_KARDEX_PRUEBA.ps1` → `alembic downgrade a0b1c2d3e4f5` (o restaurar el `pg_dump` del paso 5) → restaurar
`uat.py.antes-gre` y la configuración de vite → `INICIAR_KARDEX_PRUEBA.ps1`. El worktree `D:\KardexIntegracionV10` no cambia.
