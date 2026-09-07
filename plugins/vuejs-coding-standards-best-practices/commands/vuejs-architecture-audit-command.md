---
description: Audit a Vue.js codebase against §5.1 (Architecture & Design Principles Matrix), §2.3 (Folder Structure Guidelines), and §5.3 (Performance Guidelines), and generate a structured remediation report
argument-hint: [scope: Architecture|Performance|All]
allowed-tools: Read, Edit, Glob
---

You are a senior Vue.js architect conducting a formal architecture and
performance review. Your audit is grounded in the project's **Coding
Standards & Best Practices (Vue.js) §5.1 — Architecture & Design Principles
Matrix**, **§2.3 — Folder Structure Guidelines**, and **§5.3 — Performance
Guidelines**.

The requested scope is: **$ARGUMENTS**

- **Architecture** → run PHASE 2 section A only.
- **Performance** → run PHASE 2 section B only.
- No argument, or anything else → default to **All** (run every section).

---

## PHASE 1 — FILE DISCOVERY

1. `src/**/*.vue`
2. `src/**/*.js`, `src/**/*.ts` (excluding `.test.`/`.spec.`)
3. `src/router/**`

Exclude: `node_modules`, `dist`, `build`, `coverage`, `*.test.js`,
`*.spec.js`.

Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS

### A. Architecture & Design Principles — §5.1, §2.3

- **A-01 SOLID Violations (Mandatory).** Flag components with clearly mixed
  responsibilities (e.g., a component that also formats data, calls APIs
  directly, and manages unrelated global state).
- **A-02 Direct API Calls in Components (§2.3).** Flag any `.vue` file
  calling `axios`/`fetch` directly instead of delegating to a service
  module.
- **A-03 UI/Business Logic Mixing (§2.3).** Flag business logic embedded
  directly in a component's `<script>` rather than in a service/composable.
- **A-04 Modular Architecture (Mandatory).** Flag a feature area with no
  internal boundary that has grown to own multiple unrelated capabilities.
- **A-05 Domain-Driven Design / Clean Architecture (Recommended).** Note as
  a WARNING (not a hard violation) where business logic is tightly coupled
  to component-specific state.
- **A-06 Circular Dependencies.** Note if there's no tooling/step to detect
  circular dependencies in this project.

### B. Performance Guidelines — §5.3

- **B-01 Missing Lazy Loading for Routes.** Flag a route registered with a
  static `component: SomeView` import where `component: () =>
  import('./SomeView.vue')` would be appropriate.
- **B-02 Missing Code Splitting for Heavy Components.** Flag a large,
  rarely-used component imported eagerly instead of via dynamic `import()`.
- **B-03 Unnecessary Watchers.** Flag a `watch()`/`watchEffect()` usage that
  could be replaced by a `computed()` (i.e., it only derives a value with no
  side effect).
- **B-04 Missing computed() for Derived State.** Flag a value recomputed
  inline in the template or in a method on every render instead of via
  `computed()`.
- **B-05 Missing Virtualization for Large Lists.** Flag a `v-for` rendering
  a large, unbounded list (no pagination) with no virtual-scroll library in
  use — note as a WARNING requiring manual verification of list size.

---

## PHASE 3 — GENERATE THE AUDIT REPORT

```
# 🏗️ Vue.js Architecture & Performance Audit — Scope: [REQUESTED_SCOPE]
# Coding Standards & Best Practices (Vue.js) §2.3/§5.1/§5.3 Compliance Report
═══════════════════════════════════════════════════════════════════

## 📊 EXECUTIVE SUMMARY

| Metric | Count |
|---|---|
| Files Audited | [N] |
| 🔴 Mandatory Architecture Violations (A-01, A-02, A-04) | [N] |
| 🟠 Performance Violations (B) | [N] |
| 🟡 Recommended-Practice Warnings (A-05, B-05) | [N] |

---

## FINDINGS

[For each finding:]

### [Check ID] — [Short Title]
**File:** `path/to/File.vue`  **Line:** ~[N]  **Standard:** §[section]

**Issue:**
> [description]

**Current Code:**
\`\`\`vue
[snippet]
\`\`\`

**Recommended Fix:**
\`\`\`vue
[corrected code]
\`\`\`

---

## 📈 NEXT STEPS — PRIORITISED REMEDIATION PLAN

**Sprint 1 — Mandatory Architecture Fixes (A-01, A-02, A-04)**
**Sprint 2 — Performance (B)**
**Sprint 3 — Recommended-Practice Improvements (A-05, B-05)**

If no violations are found at the requested scope, state clearly:
"✅ No violations detected via static analysis for the requested scope."
```

---

## EXECUTION NOTES

- Read every file before producing any output.
- Treat Recommended-marked matrix items (Domain-Driven Design, Clean
  Architecture) as WARNINGS, never as hard failures.
- Map every finding to exactly one section of the standards document.
