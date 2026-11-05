# Integración de V10 en la rama `integration/kardex-v10`

Rama local aislada. **No activa V10.** `master`, la DEMO, el piloto, QA y la base principal no cambian.

## Commits

| Commit | Contenido |
|---|---|
| `849cafd` | Línea base: cierre real de dependencias del trabajo sin confirmar (679 archivos), bytes exactos |
| `d92e9ed` | Catálogos SUNAT y ubigeos que `.gitignore` ocultaba con la regla `data/` |
| `4498f52` | Los 90 archivos de V10 y sus 4 migraciones |
| Este commit | Contrato sucesor candidato, verificador y esta documentación |

## Trabajar en esta rama

`core.autocrlf=true` en el repositorio alteraría los bytes sellados. Toda operación usa `git -c core.autocrlf=false`, incluido cualquier `worktree add`.

```
python .kardex-ai/tools/kardex_v10_successor_contract.py validar --negative-controls
python .kardex-ai/tools/v10_successor/verificar_integracion_v10.py <worktree>
```

`frontend/node_modules` es un junction hacia el del repositorio, no forma parte de la rama. Antes de eliminar el worktree: `cmd /c rmdir frontend\node_modules`, para no seguir el enlace.

## Contrato sucesor

`KARDEX_V10_INTEGRATION_SUCCESSOR_V1`, `estado: CANDIDATO`, `gate_activo: false`. Declara qué reemplaza cada archivo y qué contratos históricos lo mencionan, y fija el hash de 44 herramientas históricas sin modificarlas. Hereda los invariantes de V9 y V10. No aprueba estos archivos bajo el gate V6: **el gate V6 debe fallar en esta rama** (`OFFICIAL_SUCCESSOR_SOURCE_CHANGED`), y sigue pasando en `master`. Convertirlo en gate activo requiere autorización independiente.

## Migraciones

Cadena `d0e5f1a2026` → `e1f2a3b4c5d6` → `f2a3b4c5d6e7` → `a3b4c5d6e7f8` → `b4c5d6e7f8a9`.

**No revertir con `alembic downgrade` una base con datos nuevos.** Bajar destruye `entrega_operaciones`, `gre_externas` y `gre_revision_historica`, y se rechaza si hay filas `GRE_EXTERNA*`. El procedimiento seguro es restaurar una copia verificada: se probó con datos reales de la rama y queda idéntica.

## Pendientes antes de activar

- Decisión con el responsable tributario: desde V7, sin GRE oficial ni excepción validada no hay salida real.
- Registrar el sucesor como gate activo, con autorización independiente.
- Migrar una instalación persistente exige copia restaurada y comparada antes.
- Siguiente fase: empresa compradora, catálogos de más de 100 productos con búsqueda y paginación, mensajes en español, revisión tributaria de la GRE externa, limpieza de pendientes históricos.
