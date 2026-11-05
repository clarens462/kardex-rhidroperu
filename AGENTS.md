# Kardex RHidroperu

Modular, tenant-aware ERP for warehouse, purchases and HSE.

- Read `.kardex-ai/CURRENT_AUTHORIZATION_STATE.json` and run the local driver's `validate-state` before authorization work.
- Official gate since 2026-10-31 (owner-approved): `.kardex-ai/tools/authorization_gate_v6_active.py validate-state --static-only --negative-controls` (GRE_OFFICIAL_PERSISTENCE_SUCCESSOR_V1; supersedes gates v2-v5, see `.kardex-ai/CURRENT_AUTHORIZATION_GATE.json`); full mode is PENDING for the authorized operator; the historical driver and previous gates stay unchanged.
- Truth: explicit task > real repository/runtime/DB > verified current state/manifests > KARDEX_STATE > KARDEX_DECISIONS > chat/assumptions. Read `.kardex-ai/SKILL.md` for implementation rules.
- REUSE/ADAPT > REFACTOR > CREATE.
- `listar_proyectos` uses the approved composed role/permission/tenant/project-assignment policy (owner decision 2026-10-13); preserve its role boundary and HTTP validation contract. See `.kardex-ai/diagnostics/authorization-completion-20261013/`.
- No DB migration unless explicitly proven necessary; no git add/commit unless explicitly requested.
- Exactly one route per V. Freeze the previous V before starting the next V.
- FastAPI 0.141.1 lazy routes: use `iter_route_contexts`, never infer absence from flat `app.routes` iteration.
- Historical tests preserve contracts; the latest batch test owns global accounting and exact inventory.
- Validate the target's semantics, six-role equivalence and runtime; preserve unrelated worktree changes.
- Diagnose helper failure separately from product failure. Never modify product code to satisfy a broken diagnostic.

Operating guide: `.kardex-ai/AUTHORIZATION_MIGRATION_WORKFLOW.md`.

## FRONTEND UX POLICY

- Keep interactions clear, fast and easy to use; minimize unnecessary steps/clicks, redundant buttons and confirmations without value.
- Evaluate the interaction before choosing a popup: prefer modals for simple creation/editing, pages or guided flows for complex operations, and side panels when related information benefits from staying visible.
- Make primary, secondary and destructive actions distinct; provide loading, success and actionable error feedback, and protect unsaved changes.
- Design for desktop and mobile, keyboard and screen readers; reuse the ERP identity, accessible components and existing dependencies.
- Consult installed `ui-ux-pro-max` instructions for frontend design/review when available; do not simulate use or install it automatically.
- Preserve business validations, API contracts, permissions and frozen security controls during visual improvements. Apply Graphify First before exploring code and refresh its index after changes.

## DIAGNOSTICS AND DISK BUDGET POLICY

Applies to Codex, Claude Code and project automation. Diagnostics are temporary working resources; retain essential evidence, not uncontrolled copies.

- Before artifact-heavy work, measure free disk space, estimate new artifacts and reuse resources. Below 15 GB free prefer light runs; below 10 GB do not create large clusters or full copies until space is recovered. Target at most 1 GB of new artifacts per task; justify a larger estimate before generating them.
- Reuse existing code/indices, minimal workspaces, incremental patches, small fixtures and verified disposable clusters. Do not copy the full backend/frontend for changes to one or two modules.
- Every temporary PostgreSQL cluster must have a receipt with identity, directory, disposable port, purpose and recreation fixture. Use try/finally: stop cleanly, positively verify stopped state, and remove the entire disposable cluster when no longer needed. Preserve compact evidence. Interrupted tasks must leave enough provenance for later orphan cleanup. Never remove individual pg_wal files or active/unknown clusters.
- Prefer REPORT.md, CHECKPOINT.json, hashes, PASS/FAIL summaries, relevant logs and representative final desktop/mobile screenshots. Retain failed attempts only when needed for audit, recovery or an unresolved issue. Reuse browser sessions safely; do not record videos/traces by default; remove regenerable intermediate artifacts after verification.
- Keep Graphify First. Reuse the principal index; create a separate one only for a candidate that needs it. Remove temporary indices only when no verification, mandatory hash or reproducibility depends on them. Do not rebuild the graph for a filesystem-size audit.
- At task closure: stop and verify owned temporary processes, remove eligible caches/test databases, preserve essential evidence, update manifests, record diagnostics size and final free space. Do not delete recovery backups or referenced resources; never follow symlinks/junctions during cleanup.
- Use `.kardex-ai/tools/diagnostics_cleanup.py`: audit by default, `--simulate` to save a reviewed plan, `--delete --plan ...` only after inspecting it. Non-cache cluster deletion also requires explicit provenance/closure/fixture review and fresh stopped-state checks. Preserve source workspaces or protected phases when their dependencies are uncertain.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

When the user types `/graphify`, use the installed graphify skill or instructions before doing anything else.

Rules:
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph or an earlier read already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- Dirty graphify-out/ files are expected after hooks or incremental updates; dirty graph files are not a reason to skip graphify. Only skip graphify if the task is about stale or incorrect graph output, or the user explicitly says not to use it.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.
