# Kardex RHidroperu — Modules

## Current implementation status

The repository currently contains business areas that behave like modules, but commercial module enablement is NOT yet formalized technically.

Current frontend visibility is primarily controlled by fixed roles in `AppShell.tsx` and `ProtectedRoute.tsx`.

Current backend routers are registered directly in `backend/app/main.py`.

Therefore:
- source domains exist;
- commercial entitlement/enablement does not yet exist;
- dynamic module administration does not yet exist.

## CORE / Shared Platform

Status: ACTIVE / conceptual boundary verified from shared usage.

Shared capabilities currently include or are candidates to include:
- authentication/session;
- users;
- projects;
- audit;
- shared product/catalog concepts;
- warehouses where genuinely shared;
- common documents/infrastructure;
- reusable API/client utilities;
- common UI system/components.

Rule: Core must contain only genuinely shared platform capabilities, not convenience copies of module-specific logic.

## WAREHOUSE

Status: ACTIVE

Verified capabilities include:
- stock;
- movements;
- deliveries;
- returns;
- adjustments;
- physical inventory;
- warehouse reports;
- lots/FIFO and inventory-related operations.

Current frontend group: `Almacén`.

Commercial status: not yet implemented as an entitlement.

## PURCHASES

Status: ACTIVE

Verified capabilities include:
- purchases;
- requisitions;
- quotations;
- purchase orders;
- supplier responses/portal;
- purchase documents;
- purchase-related financial/control flows.

Important:
Purchases is currently surfaced partly under the `Almacén` navigation group. This is an implementation/UI fact, not a final commercial module boundary.

Commercial status: not yet implemented as an entitlement.

## HSE

Status: ACTIVE / PARTIAL FRONTEND

Verified backend domains include:
- EPP;
- workers/cargos/matrices;
- HSE assets;
- inspections/checklists;
- replenishments;
- MAAR and evidence.

Several HSE frontend routes currently render placeholders.

Commercial status: not yet implemented as an entitlement.

## ACCOUNTING / FINANCIAL CONTROL

Status: PRESENT AS CAPABILITIES / MODULE BOUNDARY NOT YET FORMALIZED

Evidence includes:
- `CONTABILIDAD` role;
- financial movements;
- purchase payment/control-document workflows.

Do not assume the final commercial module boundary until business scope is explicitly defined.

## Future module entitlement requirement

The product must support combinations such as:
- Core + Warehouse
- Core + Warehouse + Purchases
- Core + HSE
- Core + Warehouse + Purchases + HSE

without maintaining separate product forks.

Future administration must distinguish:
1. modules enabled for the customer/installation;
2. roles;
3. permissions;
4. effective access for each user.

## Dependency rules

- Avoid circular module dependencies.
- Do not access another sellable module's internals just because a similar feature exists.
- Extract shared capability to Core/shared infrastructure only when the abstraction is genuinely shared.
- Declare required module dependencies explicitly.
- Navigation and routes must eventually derive from module entitlement plus permissions.
- A disabled module must not expose protected backend operations merely because a route exists.