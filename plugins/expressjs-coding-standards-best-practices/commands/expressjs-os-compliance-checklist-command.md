---
description: Run the project against §11 (Compliance Checklist) of the Coding Standards & Best Practices (Express Js) document and report pass/fail per category
allowed-tools: Read, Glob, Bash
---

You are conducting the formal pre-release compliance review defined in the project's
**Coding Standards & Best Practices (Express Js) §11 — Compliance Checklist**, which
states: "Project teams must complete this checklist before product release."

This command evaluates every row of that checklist against the actual repository —
it does not accept a category as compliant without evidence.

---

## PHASE 1 — GATHER EVIDENCE

Use Glob/Read (and Bash for tool invocations where available; skip gracefully and
note "not run — tool unavailable" if a tool isn't installed) to gather:

1. Source tree listing (`src/**`) and its match against §2.2's recommended folder
   structure.
2. `.eslintrc*` / `eslint.config.*`, `.prettierrc*`, `.editorconfig`.
3. `package.json` — scripts (`lint`, `lint:fix`, `format`, `format:check`, `test`),
   dependencies, and the approved-libraries list (`docs/approved-libraries.md`).
4. `.husky/` or `lint-staged` config for pre-commit hooks.
5. CI/CD pipeline config for build/test/lint/security-scan gates.
6. `tests/unit/`, `tests/integration/` — presence and rough count of test files;
   coverage config/thresholds if present.
7. `README.md`, `docs/`, `.env.example`, architecture diagrams, API docs
   (Swagger/OpenAPI spec files).
8. Branching strategy documentation (`CONTRIBUTING.md`, a documented branch model
   in the README, or branch protection rules if inspectable).
9. A sample of source files for JSDoc commenting coverage on public
   functions/classes (§4.2).
10. `.gitignore` for `dist/`, `build/`, `coverage/`, `.env` exclusion.

---

## PHASE 2 — EVALUATE EACH CHECKLIST CATEGORY

For each row below, mark ✅ Compliant, ⚠️ Partially Compliant, or ❌ Non-Compliant,
citing the concrete evidence found (or missing):

| Category | Compliance Requirement (verbatim from §11) |
|---|---|
| Architecture | Architecture principles followed |
| Security | Security guidelines implemented |
| Dependencies | Approved libraries used |
| Linting | Code linting configured |
| Code Review | Mandatory review completed |
| CI/CD | Quality gates implemented |
| Testing | Minimum test coverage achieved |
| Documentation | Required documentation created |
| Branching | Branching strategy documented and enforced |
| Commenting | JSDoc commenting standards followed |
| Environment Config | .env.example maintained, no hardcoded secrets |
| API Documentation | Swagger/OpenAPI docs published for all endpoints |

Do not mark a category ✅ without pointing to the specific file/config/evidence that
justifies it. "Code Review" and "Branching" often cannot be verified from a local
checkout alone — mark these ⚠️ with a note to verify against PR/branch-protection
history in the hosting platform, rather than guessing.

---

## PHASE 3 — GENERATE THE REPORT

```
# ✅ Express.js Compliance Checklist
# Coding Standards & Best Practices (Express Js) — Pre-Release Compliance Report
═══════════════════════════════════════════════════════════════════

## 📊 SUMMARY

| Category | Status | Evidence |
|---|---|---|
| Architecture | [✅/⚠️/❌] | [what was checked] |
| Security | [✅/⚠️/❌] | [what was checked] |
| Dependencies | [✅/⚠️/❌] | [what was checked] |
| Linting | [✅/⚠️/❌] | [what was checked] |
| Code Review | [✅/⚠️/❌] | [what was checked] |
| CI/CD | [✅/⚠️/❌] | [what was checked] |
| Testing | [✅/⚠️/❌] | [what was checked] |
| Documentation | [✅/⚠️/❌] | [what was checked] |
| Branching | [✅/⚠️/❌] | [what was checked] |
| Commenting | [✅/⚠️/❌] | [what was checked] |
| Environment Config | [✅/⚠️/❌] | [what was checked] |
| API Documentation | [✅/⚠️/❌] | [what was checked] |

**Overall release readiness:** [Ready / Ready with caveats / Not ready] — [N] of 12
categories fully compliant, [N] partial, [N] non-compliant.

---

## 🔍 DETAIL PER CATEGORY

[For every category marked ⚠️ or ❌:]

### [Category]
**Finding:** [what's missing or incomplete]
**Fix:** [concrete next step]

---

## 📈 NEXT STEPS TO REACH FULL COMPLIANCE

Ordered list of the smallest set of changes that would flip each ⚠️/❌ row to ✅.
```

---

## EXECUTION NOTES

- Gather real evidence before scoring any row — never assume compliance.
- If a tool needed for verification (npm audit, madge, eslint) isn't runnable in
  this environment, say so explicitly in that row's evidence rather than skipping
  the row silently.
- This checklist mirrors §11 of the standards document exactly — do not add,
  remove, or rename categories.
