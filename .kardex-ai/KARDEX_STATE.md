# Kardex RHidroperu — Project State

Last updated: 2026-10-01 11:17:37 -05:00
Last verified commit: abdbba33a3fa616c99912186faddab99aadc014f
Verified snapshot: KARDEX_CONTEXT_20261001-111732.zip

## Freshness

| Area | State | Evidence |
|---|---|---|
| Backend | VERIFIED | Source code included in snapshot 2026-10-01 11:17:37 -05:00 |
| Frontend | VERIFIED | React/TypeScript source included in snapshot |
| Database model/migrations | VERIFIED | SQLAlchemy models and Alembic migrations included in snapshot |
| Live PostgreSQL schema | STALE | `.ai/snapshot/DB_SCHEMA.json` belongs to prior diagnostic snapshot and may lag current source |
| Warehouse | VERIFIED | Source/routes/pages present in snapshot |
| Purchases | VERIFIED | Source/routes/pages/services present in snapshot |
| HSE | VERIFIED | Backend sources present; several frontend routes are still placeholders |
| UI/UX source | VERIFIED | Theme, typography, ERP UI system and reusable components inspected |
| API runtime | UNKNOWN | Current live FastAPI process was not verified by this context snapshot |
| Live database runtime | UNKNOWN | Current PostgreSQL runtime was not verified at snapshot time |

## Repository / Workspace

- Project root: `C:\Proyectos\kardex-rhidroperu`
- Git branch: `master`
- Git commit: `abdbba33a3fa616c99912186faddab99aadc014f`
- Worktree clean: `NO`
- PowerShell: `7.6.6`
- Frontend: React 19 + TypeScript 6 + Vite 8
- Backend: FastAPI 0.141.1 + SQLAlchemy 2.0.52 + Alembic 1.19.2
- Database driver: psycopg 3.3.5 / PostgreSQL

## Worktree changes captured by snapshot

Modified:
- `backend/app/models/__init__.py`
- `backend/app/models/requerimiento.py`
- `frontend/src/components/compras/Cotizaciones.css`
- `frontend/src/components/compras/Cotizaciones.tsx`
- `frontend/src/components/compras/NuevaCotizacion.css`
- `frontend/src/components/compras/NuevaCotizacion.tsx`

New engineering infrastructure:
- `.kardex-ai/`
- `scripts/kardex-context.ps1`
- `scripts/kardex-encoding-check.ps1`
- `scripts/kardex-postflight.ps1`
- `scripts/kardex-preflight.ps1`

## Current Work

- Active objective: establish a safe modular ERP engineering baseline before continuing feature development.
- Current phase: baseline / architecture guardrails.
- Modules in scope: Core, Warehouse, Purchases, HSE and shared platform concerns.
- Files currently in scope: `.kardex-ai/*` documentation only.
- Functional application code modified by this baseline step: none.
- Last successful verification: snapshot `KARDEX_CONTEXT_20261001-111732.zip`.

## Mandatory Future Capability

The architecture must allow a future Admin UI to manage:
- users;
- roles;
- granular permissions;
- modules enabled for the customer/installation;
- access derived from enabled modules plus user/role permissions.

Current implementation is role-based and partially hardcoded. New work must avoid increasing that coupling when a reusable authorization abstraction is appropriate.

## Notes

Real current code and runtime evidence override this state file.

A component becomes `STALE` after relevant manual edits, patches, branch/commit changes, migrations, generated-file changes, or work performed outside the verified flow.
---

## CURRENT SYNCHRONIZATION CHECKPOINT

Este bloque representa el estado real observado durante la sincronización documental.
Este checkpoint supersede las conclusiones de snapshots históricos cuando exista diferencia.

Synchronization timestamp: 2026-10-02 10:48:19 -05:00
Project root: C:\Proyectos\kardex-rhidroperu
Git branch: master
Git HEAD: abdbba33a3fa616c99912186faddab99aadc014f
Git status count: 11

### Arquitectura vigente

Áreas organizacionales: 9

HSE
Constructoras
Habilitación
Almacén
Proveedores
Contabilidad
Tesorería
Administración
Gerencia

Las áreas NO son módulos.

Arquitectura: CORE + módulos/capacidades reutilizables + área + 1 rol por usuario + permisos + alcances.

Un usuario:
- tiene exactamente un rol;
- pertenece a una sola área;
- puede trabajar con múltiples obras/proyectos.

Stock:
- stock.ver es autorización explícita;
- puede restringirse a almacenes específicos.

ERP:
- debe soportar evolución multi-tenant;
- módulo habilitado y permiso de usuario son conceptos separados.

### Estado Git observado

ENGINEERING_CHANGES = 5
FUNCTIONAL_OR_OTHER_CHANGES = 6

Los cambios funcionales/otros NO forman parte automáticamente de un commit documental.

### Readiness

COMMIT_READINESS = NOT_READY

Razón:
Primero debe finalizarse la sincronización documental y después ejecutar un gate de solo lectura para definir el alcance exacto del commit.

No se realizó:
- git add
- git commit
- reset
- checkout
- clean

### Siguiente paso

1. Verificar el contenido sincronizado.
2. Ejecutar commit-readiness de solo lectura.
3. Separar explícitamente documentación/infraestructura de cambios funcionales.
4. Solo después evaluar el commit.

---

## BASELINE PREPARATION CHECKPOINT — 2026-10-02

Project root: C:\Proyectos\kardex-rhidroperu
Branch: master
HEAD before baseline commit: abdbba33a3fa616c99912186faddab99aadc014f

## Commit scope

Included:
- 8 canonical MD files under .kardex-ai/.
- 4 PowerShell engineering scripts under scripts/.
- .gitignore is updated to exclude generated diagnostics/context artifacts.

Excluded:
- .kardex-ai/diagnostics/**.
- .kardex-ai/context/**.
- Existing functional backend/frontend modifications.

## Current status

Database: not modified by baseline preparation.
Migrations: not executed by baseline preparation.
Functional application code: not modified by baseline preparation.
Git commit: not executed.

## Next gate

Review staged file list.
Review staged diff.
Run git diff --cached --check.
Verify functional files remain unstaged.
Only then perform the explicit baseline commit.

---

## AUTHORIZATION TARGET CHECKPOINT — 2026-10-02

Project root: C:\Proyectos\kardex-rhidroperu
Branch: master
HEAD at checkpoint: abdbba33a3fa616c99912186faddab99aadc014f

Authorization target: .kardex-ai/architecture/KARDEX_AUTHORIZATION_TARGET_V1.md
Authorization target status: DESIGNED
Implementation status: NO INICIADA

User -> exactly 1 area.
User -> exactly 1 role.
Area != Module.
Projects and works are operational context.
Users may work with multiple projects.
Permissions may have resource scope.
stock.ver may be scoped to specific warehouses.
ERP target: multi-tenant.

Database: NO MODIFICADA.
Backend: NO MODIFICADO por esta sincronización.
Frontend: NO MODIFICADO por esta sincronización.
Migrations: NO EJECUTADAS.
Implementation: NO INICIADA.
