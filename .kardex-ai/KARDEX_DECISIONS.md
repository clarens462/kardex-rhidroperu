# KARDEX RHIDROPERU — DECISIONES DE INGENIERÍA

Documento: `KARDEX_DECISIONS.md`

Este archivo conserva decisiones, incidentes y reglas de prevención que deben reutilizarse en futuras sesiones de desarrollo del ERP.

---

## DEC-014 — PowerShell: expresiones de comandos dentro de arrays

- Estado: ACTIVA
- Incidente: un script de diagnóstico falló al construir un array de rutas usando invocaciones `Join-Path` sin agrupar.
- Error observado:
  `Cannot convert "System.Object[]" to the type "System.String" required by parameter "AdditionalChildPath".`
- Causa: el parser de PowerShell puede interpretar la siguiente expresión/comando como argumentos de la invocación anterior cuando las expresiones no están explícitamente agrupadas.
- Patrón obligatorio:

```powershell
$paths = @(
    (Join-Path $ROOT "path\one")
    (Join-Path $ROOT "path\two")
)
```

- Regla: cuando una invocación de comando como `Join-Path`, `Get-Item`, `Resolve-Path` u otra se utiliza como elemento de un array, agrupar explícitamente la invocación con paréntesis.
- Prevención: no depender de parsing ambiguo dentro de literales de arrays.

---

## DEC-015 — Descubrir la estructura real antes de asumir rutas

- Estado: ACTIVA
- Incidente: un diagnóstico asumió que las migraciones estaban en `backend\alembic\versions` y obtuvo `MIGRATION_FILES = 0`.
- Verificación posterior: la estructura real contiene `backend\migrations\versions`.
- Regla: un diagnóstico no puede concluir que una infraestructura no existe basándose solamente en una ruta asumida.
- Procedimiento:
  1. comprobar la ruta esperada;
  2. si está ausente o vacía, buscar el marcador estructural en el repositorio;
  3. reportar todas las ubicaciones encontradas;
  4. recién después determinar si realmente no existe.
- Prevención: los scripts de diagnóstico deben descubrir primero y concluir después.

---

## DEC-016 — Registrar los errores de scripts como conocimiento reutilizable

- Estado: ACTIVA
- Decisión: cuando un script PowerShell entregado para Kardex RHidroperu produzca un error y se identifique la solución, no basta con corregir el script actual.
- Debe registrarse:
  - patrón que falló;
  - error observado;
  - causa raíz;
  - patrón corregido;
  - regla de prevención.
- Objetivo: evitar repetir el mismo problema en futuros diagnósticos, migraciones, preflights, postflights y scripts de mantenimiento.

---

## DEC-017 — No enumerar una colección mutable mientras se modifica

- Estado: ACTIVA
- Incidente: el diagnóstico `AUTHORIZATION SOURCE GATE V1` falló en:

```powershell
foreach ($Role in $RoleCounts.Keys) {
    $RoleCounts[$Role]++
}
```

- Error observado:

```text
Collection was modified; enumeration operation may not execute.
```

- Causa: el script estaba enumerando la colección viva de claves del `Hashtable` mientras modificaba el mismo objeto.

- Patrón seguro:

```powershell
$RoleNames = @(
    "ADMIN",
    "ALMACEN",
    "HSE",
    "CONTABILIDAD",
    "CONSULTA",
    "PROVEEDOR"
)

foreach ($Role in $RoleNames) {
    $RoleCounts[$Role] = $RoleCounts[$Role] + 1
}
```

- Alternativa válida cuando las claves son dinámicas:

```powershell
$KeysSnapshot = @($RoleCounts.Keys)

foreach ($Role in $KeysSnapshot) {
    # modificar $RoleCounts aquí es seguro
}
```

- Regla: nunca enumerar `.Keys`, `.Values` u otra colección viva y mutable mientras se modifica la colección subyacente.
- Prevención: usar una lista fija de claves cuando el universo sea conocido o tomar un snapshot con `@(...)` antes de iterar.

---

## REGLA GENERAL PARA SCRIPTS POWERSHELL DE KARDEX

Antes de entregar un script:

1. Evitar expresiones ambiguas de PowerShell.
2. Agrupar invocaciones de comandos usadas dentro de arrays.
3. No enumerar colecciones mutables mientras se modifican.
4. No asumir rutas de infraestructura sin discovery.
5. No asumir tablas, columnas, funciones, endpoints ni variables de entorno.
6. Guardar diagnósticos y artefactos temporales dentro de `.kardex-ai`, nunca en `C:\Users\...\AppData\Local\Temp`.
7. Todo script que modifique archivos debe hacer postflight.
8. Todo script que modifique BD debe tener preflight, backup cuando corresponda, transacción y verify.
9. Los diagnósticos deben indicar explícitamente si modificaron o no:
   - BD;
   - backend;
   - frontend;
   - migraciones.
10. Cuando exista un error, registrar la solución en este archivo antes de continuar con tareas equivalentes.

---

## REGLA DE ARQUITECTURA

Kardex RHidroperu utiliza:

```text
CORE
  +
MÓDULOS/CAPACIDADES
  +
ÁREA ORGANIZACIONAL
  +
1 ROL POR USUARIO
  +
PERMISOS
  +
ALCANCES
```

Las áreas no son módulos.

Las obras/proyectos son contexto operativo y no sustituyen la pertenencia organizacional.

El acceso al stock debe poder concederse explícitamente mediante permiso y, cuando corresponda, restringirse a almacenes específicos.

---

## ESTADO

Este archivo es documentación de ingeniería.

No implica por sí mismo cambios en la base de datos, backend o frontend.

---

## DEC-018 — Sincronización documental y aislamiento de commits

- Estado: ACTIVA
- Decisión: antes de realizar un commit de baseline/documentación se deben sincronizar KARDEX_DECISIONS.md y KARDEX_STATE.md y volver a verificar el estado real de Git.
- El commit de baseline no debe mezclar cambios funcionales no verificados.
- No utilizar git add . para este propósito.
- Los archivos funcionales modificados deben conservarse y revisarse por separado.
- El alcance del commit debe definirse mediante archivos explícitos.

### Regla adicional de ejecución PowerShell

- Los bloques destinados a pegar directamente en una terminal interactiva no deben utilizar xit 1.
- Los scripts deben utilizar 	ry/catch y dejar la terminal disponible ante errores.
- Los scripts largos deben evitar here-strings cuando una matriz de líneas sea suficiente.
- El directorio raíz del proyecto debe verificarse explícitamente y no depender únicamente de Get-Location.

### Arquitectura vigente

Kardex RHidroperu tiene actualmente 9 áreas organizacionales:

1. HSE
2. Constructoras
3. Habilitación
4. Almacén
5. Proveedores
6. Contabilidad
7. Tesorería
8. Administración
9. Gerencia

Las áreas no son módulos.

El ERP utiliza CORE + módulos/capacidades reutilizables + áreas + roles + permisos + alcances.

La obra/proyecto es contexto operativo y no sustituye la pertenencia al área.

El usuario tiene exactamente un rol y pertenece a una sola área.

El permiso de visualización de stock puede tener alcance por almacén.

El ERP debe poder evolucionar a un modelo vendible/multi-tenant.

### Incidente registrado

Durante la creación del contrato de autorización, un bloque PowerShell falló y posteriormente la terminal mostró xit code: 1. La causa fue el uso de xit 1 dentro del catch de un bloque destinado a ejecución interactiva.

Posteriormente se detectó también que un diagnóstico ejecutado desde C:\\Users\\ACER buscó el contrato en el .kardex-ai equivocado.

Prevención: usar siempre la raíz explícita C:\\Proyectos\\kardex-rhidroperu en los scripts de diagnóstico de Kardex.

---

## DEC-019 — Baseline documental y artefactos generados

- Estado: ACTIVA
- El baseline de ingeniería/documentación se prepara mediante staging explícito.
- Nunca utilizar git add . para este baseline.
- El baseline canónico contiene únicamente los 8 MD definidos y los 4 scripts PowerShell definidos.
- Los diagnósticos generados bajo .kardex-ai/diagnostics/ no forman parte del baseline y deben permanecer fuera del repositorio.
- Los snapshots/contextos generados bajo .kardex-ai/context/ no forman parte del baseline.
- Los cambios funcionales existentes se mantienen fuera del commit documental.
- Un script de validación debe comprobar evidencia suficiente antes de declarar PASS.
- Los incidentes de scripting deben registrarse para evitar repetir el patrón.

---

## DEC-020 — AUTHORIZATION TARGET V1

- Estado: ACTIVA
- KARDEX_AUTHORIZATION_TARGET_V1.md es el documento objetivo de autorización.
- Las áreas no son módulos.
- Cada usuario tiene exactamente un área.
- Cada usuario tiene exactamente un rol.
- Los permisos representan capacidades funcionales.
- Los permisos adicionales pueden asignarse directamente a usuarios.
- Los permisos pueden tener alcance sobre recursos.
- stock.ver puede limitarse a almacenes específicos.
- Las obras son contexto operativo.
- Un usuario puede trabajar con múltiples obras.
- El ERP debe soportar múltiples tenants.
- La autorización debe separarse de la disponibilidad del módulo.
- El backend es la autoridad final.
- La migración debe ser progresiva y pasar por Reuse Gate.
- Implementación: NO INICIADA.

---

## DEC-021 — E2-C2A: LECTURA DE RESPONSABILIDADES DE ROLES CON roles.ver

- Estado: ACTIVA (autorizada por el propietario el 2026-11-18; rama fix/v10-admin-usuarios-roles sobre 2f5629f; sin push ni merge).
- Problema: GET /api/v2/roles/{id}/capacidades y /api/v2/roles/catalogo/capacidades exigían roles.capacidades.ver, permiso que no existe en el catálogo ni lo crea ninguna migración o instalador. Ningún usuario podía consultarlas (403 para todo administrador).
- Decisión: la CONSULTA exige roles.ver (concesión personal con alcance de la organización, ya incluida en el paquete del administrador). Mismo PDP (_detalle_permiso_v2, requiere_personal=True, contexto tenant); el rol se busca siempre dentro de la organización del actor (roles de otra organización: 404).
- Sin cambios: la CONFIGURACIÓN sigue exigiendo roles.capacidades.gestionar, que no existe: la edición de responsabilidades permanece deshabilitada en el servidor (403). Los roles legacy, de sistema o asignados siguen en solo lectura. No se crean permisos, no se amplía la delegación (solo onboarding.ver y catalogos.unidades.gestionar siguen delegables) ni se concede nada nuevo.
- Contratos: los archivos fijados por E2-C2A (roles_definiciones.py, permission.py) no cambian; la cobertura de rutas conserva sus guardas (consultar->_admin, catalogo->_admin, actualizar->_admin) y D1A sigue apagado por defecto.
- Pendiente de decisión separada: crear roles.capacidades.gestionar (migración), su concesión y la política de delegación para editar responsabilidades de roles personalizados.
