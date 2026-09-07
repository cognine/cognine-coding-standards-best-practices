---
description: Audit an Angular codebase against §5.1 (Architecture & Design Principles Matrix), §2.3 (Folder Structure Guidelines), and §5.3 (Performance Guidelines), and generate a structured remediation report
argument-hint: [scope: Architecture|Performance|All]
allowed-tools: Read, Edit, Glob
---

You are a senior Angular architect conducting a formal architecture and
performance review. Your audit is grounded in the project's **Coding Standards &
Best Practices (Angular) §5.1 — Architecture & Design Principles Matrix**,
**§2.3 — Folder Structure Guidelines**, and **§5.3 — Performance Guidelines**.

The requested scope is: **$ARGUMENTS**

- **Architecture** → run PHASE 2 section A only.
- **Performance** → run PHASE 2 section B only.
- No argument, or anything else → default to **All** (run every section).

---

## PHASE 1 — FILE DISCOVERY

1. `src/app/**/*.ts` (excluding `.spec.ts`)
2. `src/app/app.routes.ts` (or equivalent routing config)
3. `angular.json`, `tsconfig.json`

Exclude: `node_modules`, `dist`, `build`, `coverage`, `.angular`, `*.spec.ts`.

Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS

### A. Architecture & Design Principles — §5.1, §2.3

- **A-01 SOLID Violations (Mandatory).** Flag components/services with clearly
  mixed responsibilities (e.g., a component that also formats data, calls HTTP
  APIs, and manages global state).
- **A-02 Tight Coupling (Mandatory).** Flag a class that directly instantiates a
  concrete dependency instead of using Angular's DI (`inject()` or
  constructor-based injection).
- **A-03 Direct API Calls in Components (§2.3).** Flag any component file
  calling `HttpClient` methods directly instead of delegating to a service.
- **A-04 UI/Business Logic Mixing (§2.3).** Flag business logic embedded
  directly in a component class rather than in a service/composable — UI logic
  should stay in components; business logic belongs in services.
- **A-05 Modular Architecture (Mandatory).** Flag a `features/` area with no
  internal module boundary that has grown to own multiple unrelated
  capabilities.
- **A-06 Domain-Driven Design / Clean Architecture (Recommended).** Note as a
  WARNING (not a hard violation) where business logic is tightly coupled to
  Angular-specific types.
- **A-07 Circular Dependencies.** Note if there's no tooling/step to detect
  circular dependencies in this project.

### B. Performance Guidelines — §5.3

- **B-01 Missing Lazy Loading.** Flag a `features/` route registered eagerly in
  routing config where `loadComponent`/`loadChildren` would be appropriate.
- **B-02 Missing OnPush.** Flag a `.component.ts` file with no
  `changeDetection: ChangeDetectionStrategy.OnPush` in its `@Component`
  decorator.
- **B-03 Missing trackBy.** Flag a `*ngFor` usage with no `trackBy` function.
- **B-04 Heavy Template Logic.** Flag a template performing non-trivial
  computation inline (a method call with branching logic invoked directly in
  the template) instead of in the component class or a memoized signal/pipe.
- **B-05 Missing Virtual Scrolling.** Flag a template rendering a large,
  unbounded list (`*ngFor` over data with no pagination) with no CDK Virtual
  Scroll usage — note as a WARNING requiring manual verification of list size.
- **B-06 Uncached Repeated API Calls.** Flag a service method making the same
  API call repeatedly with no caching (`shareReplay`, a signal store, or
  equivalent) where the data is unlikely to change between calls.

---

## PHASE 3 — GENERATE THE AUDIT REPORT

```
# 🏗️ Angular Architecture & Performance Audit — Scope: [REQUESTED_SCOPE]
# Coding Standards & Best Practices (Angular) §2.3/§5.1/§5.3 Compliance Report
═══════════════════════════════════════════════════════════════════

## 📊 EXECUTIVE SUMMARY

| Metric | Count |
|---|---|
| Files Audited | [N] |
| 🔴 Mandatory Architecture Violations (A-01–A-05) | [N] |
| 🟠 Performance Violations (B) | [N] |
| 🟡 Recommended-Practice Warnings (A-06, B-05) | [N] |

---

## FINDINGS

[For each finding:]

### [Check ID] — [Short Title]
**File:** `path/to/file.ts`  **Line:** ~[N]  **Standard:** §[section]

**Issue:**
> [description]

**Current Code:**
\`\`\`ts
[snippet]
\`\`\`

**Recommended Fix:**
\`\`\`ts
[corrected code]
\`\`\`

---

## 📈 NEXT STEPS — PRIORITISED REMEDIATION PLAN

**Sprint 1 — Mandatory Architecture Fixes (A-01–A-05)**
**Sprint 2 — Performance (B)**
**Sprint 3 — Recommended-Practice Improvements (A-06, B-05)**

If no violations are found at the requested scope, state clearly:
"✅ No violations detected via static analysis for the requested scope."
```

---

## EXECUTION NOTES

- Read every file before producing any output.
- Treat Recommended-marked matrix items (Domain-Driven Design, Clean
  Architecture) as WARNINGS, never as hard failures.
- Map every finding to exactly one section of the standards document.
