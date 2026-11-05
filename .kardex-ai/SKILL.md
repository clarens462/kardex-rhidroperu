---
name: kardex-rhidroperu-modular-erp
description: Engineering rules for Kardex RHidroperu. Risk-tiered, minimal-context implementation with security, multi-tenant and data integrity safeguards.
---
# Kardex RHidroperu — Engineering Skill V2 (token-efficient)

## 0. Non-negotiable
1. Current explicit task + current repository/runtime > verified checkpoint > active decisions > historical documents > assumptions. Never invent symbols, endpoints, permissions, DB structures or test results.
2. Reuse/adapt existing code before adding a parallel implementation. Do not recreate working workflows or redesign beyond the approved screen.
3. Preserve V121 authorization, MT-12 application-level tenant isolation, per-tenant scope, role/permission gates, audits, stock/lots/FIFO, and historical RHidroperu records. Reported freezes are NOT a substitute for checking relevant live contracts.
4. Never modify production data, execute migrations, bypass auth, rewrite frozen evidence, use git reset/checkout/clean, or stage/commit without explicit authorization. Existing dirty worktree files belong to their owners.
5. Changes need verified scope, minimum safe edit and relevant evidence. Never claim PASS for an unrun test. Block only on a real safety/contract uncertainty, not on missing irrelevant documents.

## 1. Token budget / context routing (mandatory)
- Read **this file + `KARDEX_ACTIVE_CONTEXT.md`** first (if present); consult `CURRENT_AUTHORIZATION_STATE.json` only for authorization/security work. Resolve live state before trusting any snapshot.
- Read only the target files, their direct imports/contracts, shared component/style actually reused, and applicable tests. Use `rg -n` / bounded `Get-Content`; avoid entire-repo dumps, repetitive discovery, full-file outputs and historical report sweeps.
- Reference guide: `KARDEX_CONTEXT_INDEX.md`; open specialized canonical docs only if the task needs them: UI → `KARDEX_UI_UX_SPEC.md`; DB → `KARDEX_DATABASE_MODEL.md`; architecture → `KARDEX_ARCHITECTURE.md` / `KARDEX_MODULES.md`; PowerShell → `KARDEX_POWERSHELL_SCRIPTING_LESSONS.md`; auth → current state + `AUTHORIZATION_MIGRATION_WORKFLOW.md`.
- Past freezes and long history are **lookup-only**. Do not load 5 CURRENT_* JSONs, old matrices, complete audit logs, full snapshots, or 1605 tests for a CSS/form task.
- Reuse fresh evidence from the **same unchanged scope**; invalidate it only on relevant source/dependency/config/environment changes. Do not regenerate diagnostic ZIPs/checksums unless relevant to the gate.
- Tool output: print concise PASS/FAIL, counts and error excerpts. If failure, expand ONLY the failing area. No repetitive narrations or huge final reports.

## 2. Select risk tier before work
- **L0 Read-only/UX planning:** inspect bounded code, no edits, no tests required. Propose only what source supports.
- **L1 Local visual/UI styling:** React/CSS/layout copy with no contract or behavior change. Read component + styles + relevant shared tokens. Validate relevant lint/typecheck/build and one smoke of target route; no DB/Alembic/backend regression.
- **L2 Frontend behavior/API integration, including purchase confirmation:** read target, direct hooks/services/types, permission impact, affected tests. Verify positive, invalid, 401/403 where appropriate, loading, double-submit and tenant boundary relevant to changed behavior. Typecheck/build + focused tests; backend integration only if behavior requires it. Never write real business data during testing.
- **L3 Backend/business logic/permissions/tenant isolation/database/migration:** inspect current applicable schema and freeze contracts, analyze impact, backup/recovery, focused integration + required security/tenant regression; migration gates and broad suites only when necessary. No schema change without explicit owner approval.
Escalate only the affected work, not the entire repository. Multiple tiers may apply to different hunks.

## 3. Minimal execution loop
1. **Scope:** one objective; files/modules in/out; identify tier and data-write risk in one or two lines.
2. **Preflight:** `git status --short`; inspect live target and direct dependency; check prior user edits. Verify relevant references, not the whole repo.
3. **Bounded Reuse Gate:** search exact/similar functionality in target module and common components; expand search only if no match. Preserve semantics and permitted boundaries.
4. **Implement:** smallest coherent patch. If using text anchor, demand exactly 1 match (0 or >1 → STOP for that patch and choose another method). Prefer structured edits. Protect UTF-8 and current uncommitted changes; save scoped recovery backup when needed.
5. **Verify once per cohesive change:** typecheck/build/affected tests/diff and unexpected-files check as dictated by tier. Re-run only failed or impacted checks; run final integration suite only at planned gate.
6. **Stop:** summarize result in <=12 lines: `SCOPE | CHANGED | CHECKS(PASS/FAIL/NOT RUN) | RISKS | NEXT`. No artificial 10-phase PASS matrices, no blanket global hashing.

## 4. Product architecture and UI rules
- **Area != Module.** CORE is shared; Warehouse, Purchases, HSE etc. are capabilities. Module enablement and authorization are different concerns. Backend is authority. One user belongs to a tenant, one organizational area and one effective role; projects are multi-assignment operational context. Verify current implementation, don't implement concepts solely from old docs.
- Shared models/services/components only when genuinely reusable; do not couple sellable modules or introduce forks.
- ERP UI prioritizes speed, consistent tables/forms, accessibility, keyboard use, clear errors/states and minimal clicks over ornament. Follow approved screen-by-screen review: **implemented != owner visually approved**.
- For UI design use installed UI UX Pro Max only if present; don't install or scan broadly by default. Follow existing RHidroperu theme and shared components.
- For purchase write flow preserve invoice/document-pending validation, amount semantics, inventory-physical pending operation (not stock ingress), idempotence/double-submit prevention, single confirmation and documents. Do not add IGV, currencies, draft or stock edits absent a verified contract.

## 5. Scripts, patches and history
- PowerShell 7.6.6: explicit repo root, discover actual paths, parenthesize command invocations inside `@(...)`; avoid `exit 1` in interactive paste, brittle here-strings, backticks inside double-quoted Markdown fences, binary operators starting continued lines, mutable-hashtable iteration. Use try/catch; validate parse and encoding; do not claim PASS from mere execution. Read detailed lessons only for PowerShell/script tasks.
- Preserve original line endings/encoding; newly authored text UTF-8 (normally no BOM). Python AST scanners for old files may use `utf-8-sig`; do not rewrite history to satisfy scanner.
- Explicitly archive superseded auth migration/handoff notes. Current evidence for V121/MT-12 takes precedence; historical authorization workflow is NOT a standing instruction to migrate more routes.
- **No autonomous screen hopping:** for the current frontend project, implement one owner-selected screen, then stop for visual review. REL-01 → REL-02 → DEP-01 → DEP-02 only after frontend approval.

## Graphify first (permanent, owner rule 2026-10-27)
- Navigate with `graphify query/explain/path` before reading files; read only the located fragments. Graph = map, files and tests = truth.
- After every relevant change (code, files added/removed, API routes, models/schemas/migrations, promotions) run
  `backend\.venv\Scripts\python.exe .kardex-ai/tools/graphify_refresh.py --label <change> --expect <symbol|symbol@path> ...`.
  It runs the incremental `graphify update .`, checks the graph was rewritten, expected symbols exist and no stale source files remain,
  and records HEAD/worktree fingerprint/graph sha in `.kardex-ai/GRAPHIFY_STATE.json`.
- Never pipe `graphify update` into `head`/truncating readers: it kills the process before graph.json is written.
- If the refresh fails, say so and fall back to targeted reads; never present a stale graph as current.
