---
description: Audit an Express.js codebase against §2 (Naming Conventions, Folder and File Structure) and §3 (File Naming Conventions), and generate a structured remediation report
argument-hint: [scope: Naming|Structure|All]
allowed-tools: Read, Edit, Glob
---

You are a senior Node.js/Express engineer conducting a naming and structure review.
Your audit is grounded in the project's **Coding Standards & Best Practices (Express
Js) §2 — Naming Conventions, Folder and File Structure** and **§3 — File Naming
Conventions**.

The requested scope is: **$ARGUMENTS**

- **Naming** → run PHASE 2 section A only.
- **Structure** → run PHASE 2 section B only.
- No argument, or anything else → default to **All** (run every section).

---

## PHASE 1 — FILE DISCOVERY

1. `src/**/*.js`, `src/**/*.ts` (or the repo's actual source root)
2. `.eslintrc*`, `.prettierrc*` (to check single-quote/semicolon enforcement)

Exclude: `node_modules`, `dist`, `build`, `coverage`, `*.test.js`, `*.spec.js`,
`*.api.test.js`, `tests/`.

Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS

### A. Naming Conventions — §2.1

- **A-01 camelCase.** Flag variable/function/method declarations not in camelCase
  (e.g. `snake_case`, `PascalCase` for a function name).
- **A-02 PascalCase Classes.** Flag any `class` declaration not in PascalCase.
- **A-03 UPPER_CASE Constants.** Flag a `const` clearly used as a fixed
  configuration/limit value (all-caps naming convention expected, e.g.
  `MAX_RETRIES`, `DB_HOST`) that is instead camelCase.
- **A-04 kebab-case Files/Folders.** Flag any file or folder name not in
  kebab-case.
- **A-05 Quote Style.** Flag double-quoted string literals where the project's
  ESLint config enforces single quotes (§2.1: "use single quotes for strings").
- **A-06 Missing Semicolons.** Flag statements missing a trailing semicolon
  where ESLint is configured to enforce them.

### B. File Naming & Folder Structure — §2.2, §2.3, §3

- **B-01 Recommended Directory Structure.** Compare the actual source tree
  against `routes/`, `controllers/`, `services/`, `repositories/`, `middleware/`,
  `validators/`, `errors/`, `config/`, `utils/`, `tests/unit/`,
  `tests/integration/`. Note missing directories as WARNINGS.
- **B-02 File Naming by Type (§3.2).** For each file, confirm its suffix matches
  its role: routes → `*.routes.js`; controllers → `*.controller.js`; services →
  `*.service.js`; repositories → `*.repository.js`; middleware →
  `*.middleware.js`; validators → `*.validator.js`; unit tests → `*.test.js` or
  `*.spec.js`; integration tests → `*.api.test.js`.
- **B-03 Layer Leakage.** Flag route/controller files with direct DB/ORM calls,
  or service files referencing `req`/`res`/`next`.
- **B-04 Centralized Error Handling.** Flag if no `errors/` directory (or
  equivalent custom error class module) exists.
- **B-05 Hardcoded Environment Values.** Flag literal environment-looking values
  in source files outside `config/`.
- **B-06 Build Output Committed.** Flag if `dist/`, `build/`, or `coverage/`
  appear tracked instead of git-ignored.
- **B-07 Lock File Missing.** Flag if no dependency lock file is present.
- **B-08 No Clear Entry Point.** Flag if no `app.js`/`server.js` exists.
- **B-09 Circular Dependencies.** Run `npx madge --circular src/` if available;
  otherwise note it as a manual step.

---

## PHASE 3 — GENERATE THE AUDIT REPORT

```
# 🏷️ Express.js Naming & Structure Audit — Scope: [REQUESTED_SCOPE]
# Coding Standards & Best Practices (Express Js) §2/§3 Compliance Report
═══════════════════════════════════════════════════════════════════

## 📊 EXECUTIVE SUMMARY

| Metric | Count |
|---|---|
| Files Audited | [N] |
| 🔴 Naming Convention Violations (§2.1) | [N] |
| 🟠 File Naming / Structure Violations (§2.2–§2.3, §3) | [N] |
| ⚠️ Warnings (manual verification) | [N] |

---

## FINDINGS

[For each finding:]

### [Check ID] — [Short Title]
**File:** `path/to/file.js`  **Line:** ~[N]  **Standard:** §[section]

**Issue:**
> [description]

**Current Code:**
\`\`\`js
[snippet]
\`\`\`

**Recommended Fix:**
\`\`\`js
[corrected code]
\`\`\`

---

## 📈 NEXT STEPS — PRIORITISED REMEDIATION PLAN

**Sprint 1 — Naming Convention Fixes (A)**
**Sprint 2 — File Naming & Layer Separation (B)**

If no violations are found at the requested scope, state clearly:
"✅ No violations detected via static analysis for the requested scope."
```

---

## EXECUTION NOTES

- Read every file before producing any output.
- Do not report false positives — an ambiguous case (e.g. A-03's constant-vs-variable
  judgment call) becomes a WARNING, not a hard violation.
- Map every finding to exactly one section of the standards document.
