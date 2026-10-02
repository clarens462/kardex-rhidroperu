# Kardex RHidroperu — UI/UX Specification

## Product character

Operational ERP.

Priority order:
1. task clarity;
2. speed of operation;
3. consistency;
4. error prevention;
5. low training burden;
6. visual polish.

UI must not become decorative at the cost of operational efficiency.

## Verified design system

Brand/theme source:
`frontend/src/styles/rhidroperu-theme.css`

Verified primary colors:
- Navy: `#282C73`
- Blue: `#58A4CE`
- Lime: `#A6F052`

Verified semantic/theme variables also cover:
- background/surface;
- text levels;
- borders;
- danger;
- warning;
- focus.

Typography source:
`frontend/src/styles/typography.css`

General ERP UI source:
`frontend/src/styles/erp-ui.css`

Reusable form source:
`frontend/src/components/erp/ErpForm.tsx`

Verified reusable form components include:
- `ErpFormSection`
- `ErpFormSubsection`
- `ErpField`
- `ErpOptionalField`
- form action structures in the same component family

Navigation source:
`frontend/src/components/AppShell.tsx`

Authorization UX source:
`frontend/src/components/ProtectedRoute.tsx`

## Current navigation behavior

Current sidebar groups:
- General
- Almacén
- HSE
- Seguridad
- Gestión

Visibility currently depends primarily on hardcoded roles.

Target evolution:
navigation must eventually derive from:
- enabled commercial modules;
- effective user permissions.

Do not redesign the sidebar independently of that future architecture.

## Mandatory UI reuse gate

Before creating a screen, component or interaction:
1. inspect related existing screens;
2. inspect reusable ERP components;
3. inspect existing table/search/filter/modal patterns;
4. inspect theme and typography;
5. reuse/adapt the closest proven interaction;
6. create a new visual/interaction pattern only if existing patterns are unsuitable.

## Search/filter UX

A search implementation is not merely an input field.

When an existing proven search/filter interaction is available, preserve or reuse as appropriate:
- debounce behavior;
- loading state;
- empty state;
- error state;
- clear/reset behavior;
- result selection;
- keyboard usability where available;
- consistent placement and styling.

Domain-specific query restrictions may differ even when interaction behavior is shared.

## Operational forms

Use existing ERP form components when suitable.

Forms should:
- group related fields;
- clearly mark required data;
- show validation near the affected field;
- keep primary action obvious;
- avoid unnecessary modal nesting;
- preserve entered data after recoverable errors;
- distinguish optional information without overwhelming the operator.

## Tables

Tables are first-class operational surfaces.

Prefer:
- readable column hierarchy;
- stable action placement;
- predictable sorting/filtering;
- clear numeric alignment;
- explicit empty/loading/error states;
- actionable row states;
- minimal horizontal complexity when possible.

Do not replace a functional table with cards solely for aesthetics.

## Feedback and safety

Required as applicable:
- loading feedback;
- successful operation feedback;
- useful error message;
- destructive-action confirmation;
- disabled state with understandable reason;
- preservation of user context after operation.

## Administration UX target

Future `/administracion` must evolve from placeholder into an operational administration area for:
- users;
- roles;
- permissions;
- module availability/configuration.

The UX should make effective access understandable:
- which modules are available;
- which role(s) a user has;
- which permissions are inherited;
- which actions are unavailable and why.

Exact screen design is deferred until authorization data model and API contracts are designed.

## Anti-drift rule

Do not introduce a new UI language for a new module.

When a new module requires a genuinely new pattern:
- document why;
- make the pattern reusable;
- update this specification;
- apply it consistently.