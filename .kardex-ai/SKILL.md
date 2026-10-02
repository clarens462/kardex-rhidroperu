# Kardex RHidroperu Modular ERP Engineering Skill

## Purpose
Use this skill for development, debugging, extension, refactoring, database evolution, UI/UX work, PowerShell automation, and module packaging in Kardex RHidroperu.

Primary objectives:
- prevent stale-context edits and duplicated implementation;
- prefer reuse/adaptation over rewriting;
- preserve modular architecture and future module sales;
- keep database changes normalized and migration-safe;
- maintain consistent, user-friendly ERP UI/UX;
- ensure PowerShell 7.6.6 compatibility and UTF-8 safety.

## Golden Rules
1. REAL CURRENT CODE > VERIFIED STATE > DECISIONS > CHAT MEMORY > MODEL ASSUMPTIONS.
2. REUSE/ADAPT > REFACTOR > CREATE NEW.
3. BUSINESS LOGIC -> DATABASE DESIGN -> BACKEND CONTRACT -> UI/UX -> IMPLEMENTATION.
4. CORE must remain stable; modules must be independently activatable where possible.

---

## 1. Mandatory Integrity Rules

1. Never assume the current contents of a source file.
2. Never invent an endpoint, class, method, model, table, column, service, component, permission, route, folder, or database relationship without verification.
3. Before modifying an existing file, inspect its current content or use a current context snapshot containing it.
4. Before adding any new symbol or feature, run the Reuse Gate.
5. Before applying any text replacement, verify anchor count:
   - 0 matches -> STOP (`ANCHOR_NOT_FOUND`)
   - 1 match -> patch may proceed
   - >1 matches -> STOP (`AMBIGUOUS_ANCHOR`)
6. Never continue after a critical preflight failure as if the task succeeded.
7. Every change must have an explicit scope.
8. Every modification must be followed by relevant verification.
9. Never claim success from "patch applied" alone.
10. Prefer full-file replacement for small/medium files when safer than fragile text patching.
11. Do not package secrets into context snapshots.
12. Never create a second implementation when an existing one can be reused or adapted.

---

## 2. Reuse Gate (MANDATORY)

Before creating a new implementation, search for existing equivalent or similar behavior.

Evaluate in this order:

1. Does the exact functionality already exist?
   - YES -> reuse it.
2. Does similar functionality already exist?
   - YES -> adapt/extend it.
3. Is existing functionality usable after a small refactor?
   - YES -> refactor minimally, then reuse.
4. Are there multiple competing implementations?
   - YES -> STOP and report architectural conflict.
5. Only when none applies -> create a new implementation.

### Canonical example: search engine
If a search/filter engine already works in Purchases and Deliveries, a new search engine for Requisitions must NOT be created from zero unless the existing engine is demonstrably unsuitable.

Required approach:
- locate the working search implementation;
- identify its reusable contract/components/services;
- determine the minimum adaptation needed for Requisitions;
- preserve behavior already proven in production/workflow;
- avoid duplicate filtering logic, query parsing, pagination, debounce, state handling, or UX patterns.

The existence of a working pattern is stronger evidence than remembered design intent.

---

## 3. Source-of-Truth Priority

When information conflicts, use this order:

1. Current explicit user instruction, unless it requires bypassing mandatory integrity controls.
2. Current repository / runtime / database schema / Git / generated API schema.
3. `KARDEX_STATE.md`
4. `KARDEX_DECISIONS.md`
5. `KARDEX_ARCHITECTURE.md`
6. `KARDEX_DATABASE_MODEL.md`
7. `KARDEX_MODULES.md`
8. `KARDEX_UI_UX_SPEC.md`
9. Current-chat context
10. Prior-chat memory
11. Model assumption — never sufficient to modify code

---

## 4. Required Workflow for Any Functional Change

### Phase A — Task Scope
Declare:
- objective;
- modules in scope;
- modules out of scope;
- expected target files;
- database impact;
- backend impact;
- frontend/UI impact;
- migration impact;
- verification required.

### Phase B — Context Gate
Check:
- branch/commit known?
- target files current?
- database schema current?
- module boundaries known?
- related reusable implementation already inspected?
- user manually changed files since last verification?

If not, request:
- current target files, or
- fresh snapshot from `scripts/kardex-context.ps1`.

### Phase C — Reuse Gate
Search for:
- equivalent service;
- equivalent endpoint;
- equivalent query/filter/search;
- equivalent UI component;
- equivalent data model;
- equivalent validation;
- equivalent permission;
- equivalent migration pattern.

Do not design a new implementation before this inspection.

### Phase D — Business Logic
Validate:
- actor;
- business rule;
- inputs;
- outputs;
- edge cases;
- permissions;
- module ownership;
- cross-module dependencies.

### Phase E — Database Design
Before adding/changing schema:
- search for existing concept/entity;
- determine Core vs module ownership;
- review normalization;
- review keys/constraints/indexes;
- check duplicate semantic fields;
- assess migration/backward compatibility;
- avoid destructive changes when additive migration is possible.

### Phase F — Architecture Impact
Classify:
- LEVEL 1: local change
- LEVEL 2: cross-layer change
- LEVEL 3: architectural/module/database change

LEVEL 3 requires an impact analysis before code:
- business logic;
- database;
- backend;
- frontend;
- modules affected;
- reuse opportunities;
- backward compatibility;
- migration;
- risks.

### Phase G — Change Design
Prefer smallest coherent change.
Do not write code until dependencies and reuse opportunities are verified.

### Phase H — Backup / Recovery
Create timestamped backup unless a verified Git recovery point is intentionally used.

### Phase I — Apply
Preferred order:
1. reuse existing implementation;
2. adapt/extend existing implementation;
3. small refactor to make reusable;
4. structured edit;
5. exact single-anchor patch;
6. raw regex only when uniquely bounded and verified.

### Phase J — Postflight
As applicable:
- syntax/compile;
- tests;
- static analysis;
- duplicate detection;
- database migration checks;
- API behavior;
- UI route/render checks;
- UTF-8 validation;
- PowerShell parse/runtime checks;
- Git diff;
- unexpected modified files.

---

## 5. Modular ERP Architecture Rules

Kardex RHidroperu is sold by modules.

Target conceptual structure:
- CORE
- Warehouse
- Purchases
- HSE
- future modules

Rules:
1. Core contains shared platform capabilities, not module-specific business logic.
2. A module should be activatable/deactivatable without breaking unrelated modules.
3. Shared capabilities must not be duplicated across modules.
4. Avoid circular dependencies between modules.
5. Cross-module access should use explicit contracts/services, not arbitrary internal-table coupling.
6. Navigation, permissions and UI visibility should reflect enabled modules.
7. New modules must declare dependencies.
8. Module-specific customization must not fork the whole product unnecessarily.

Before adding a dependency:
- Is this really a Core concern?
- Can the dependency be expressed through a shared contract?
- Does this couple two sellable modules?
- Can one module still work if the other is disabled?

---

## 6. Database Normalization Rules

Before adding a table or column:
1. Search whether the concept already exists.
2. Identify semantic duplicates.
3. Decide whether the entity belongs to Core or a module.
4. Prefer normalized relationships over copied data.
5. Use explicit PK/FK/unique/check constraints as appropriate.
6. Add indexes for actual access patterns, not speculative ones.
7. Prefer additive migrations over destructive rewrites.
8. Never overwrite existing schema logic without inspecting migrations and current model usage.
9. Reuse existing entities when the business concept is the same.
10. Record significant schema decisions.

If a new module needs an existing concept (e.g. person, organization, user), reference the shared entity rather than creating module-specific duplicates unless business semantics are genuinely different.

---

## 7. UI/UX Rules

Kardex RHidroperu is an operational ERP. Prioritize productivity, clarity, consistency and error prevention.

### UX principles
- frequent actions visible;
- minimize unnecessary clicks;
- tables are first-class operational surfaces;
- filters/search should be predictable and reusable;
- destructive actions require clear confirmation;
- forms must show validation near the field;
- loading/empty/error/success states must be explicit;
- preserve user context after actions when possible;
- keyboard efficiency is desirable for repetitive operational workflows;
- avoid hidden actions for frequent tasks;
- do not add visual complexity without operational benefit.

### UI consistency rule
Before designing a new screen:
1. inspect related existing screens;
2. inspect reusable components;
3. inspect `KARDEX_UI_UX_SPEC.md`;
4. preserve spacing, typography, hierarchy, buttons, tables, filters, modals and feedback patterns;
5. prefer extension of existing patterns over introducing a new visual language.

### Search/filter UX
If a working search/filter pattern already exists, reuse its interaction model unless there is a documented reason not to.

---

## 8. PowerShell 7.6.6 Standard

Target runtime: PowerShell 7.6.6.

Scripts must:
- be written for PowerShell 7.6.6;
- use `$ErrorActionPreference = 'Stop'` for critical phases;
- avoid fragile backtick line continuations when possible;
- prefer arrays, splatting, here-strings and explicit variables;
- use `Join-Path`;
- handle paths with spaces;
- print clear PASS/FAIL sections;
- stop on failed invariants;
- avoid silent errors;
- avoid destructive commands unless explicitly intended;
- report modified files.

Before delivering a modifying PowerShell script, review:
- quoting;
- interpolation;
- regex escaping;
- here-string delimiters;
- array behavior;
- pipeline behavior;
- path handling;
- encoding;
- exception behavior.

---

## 9. UTF-8 Safety

UTF-8 errors are considered implementation failures.

Rules:
1. Detect current encoding when relevant.
2. Preserve valid existing encoding unless migration is intentional.
3. For new text files, prefer UTF-8 without BOM unless project tooling requires otherwise.
4. Validate important files after write.
5. Never corrupt accents, `ñ`, symbols, JSON, SQL or source files through implicit encoding conversion.
6. Avoid using encoding-sensitive PowerShell operations blindly.

Recommended write pattern when exact UTF-8 no-BOM behavior matters:

```powershell
$Utf8NoBom = [System.Text.UTF8Encoding]::new($false)
[System.IO.File]::WriteAllText($Path, $Content, $Utf8NoBom)
```

---

## 10. Patch Safety Protocol

For anchor-based edits:

```text
ANCHOR
Expected count: 1
Actual count: N
```

Rules:
- N=0 -> STOP
- N=1 -> allowed
- N>1 -> STOP

After patch:
- verify new symbol count;
- parse/analyze file;
- inspect diff;
- verify no duplicate implementation;
- verify encoding.

---

## 11. New Chat / Handoff Protocol

Minimum:
- `SKILL.md`
- `KARDEX_STATE.md`
- `KARDEX_DECISIONS.md`

For code changes also require:
- current task-relevant files, or
- fresh context snapshot.

Recommended starter message:
> Continue Kardex RHidroperu. Apply the Kardex RHidroperu Modular ERP Engineering Skill. Review the attached state/context before proposing code changes.

"Continue" means continue from latest verified repository state, not remembered code.

---

## 12. State Freshness

States:
- VERIFIED
- STALE
- UNKNOWN
- NOT_REQUIRED

Any manual edit, patch, branch switch, pull, generated-file change, DB migration, or new chat without fresh context may invalidate relevant areas.

---

## 13. Completion Standard

End each implementation phase with:

```text
RESULT
Scope: PASS
Context: PASS
Reuse Gate: PASS
Business Logic: PASS / NOT REQUIRED
Database Design: PASS / NOT REQUIRED
Architecture Impact: PASS / NOT REQUIRED
Backup: PASS / GIT RECOVERY VERIFIED
Modification: PASS
UTF-8: PASS / NOT REQUIRED
Static Analysis: PASS / NOT RUN
Tests: PASS / NOT RUN
Runtime: PASS / NOT REQUIRED
Unexpected files changed: 0
Overall: PASS
```

Never infer PASS for checks not performed.
