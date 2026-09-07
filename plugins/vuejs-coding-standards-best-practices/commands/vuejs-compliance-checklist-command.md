---
description: Run the project against §11 (Compliance Checklist) of the Coding Standards & Best Practices (Vue.js) document and report pass/fail per category
allowed-tools: Read, Glob, Bash
---

You are conducting the formal pre-release compliance review defined in the
project's **Coding Standards & Best Practices (Vue.js) §11 — Compliance
Checklist**, which states: "Project teams must complete this checklist
before product release."

This command evaluates every row of that checklist against the actual
repository — it does not accept a category as compliant without evidence.

---

## PHASE 1 — GATHER EVIDENCE

Use Glob/Read (and Bash for tool invocations where available; skip
gracefully and note "not run — tool unavailable" if a tool isn't installed)
to gather:

1. Source tree listing (`src/**`) and its match against §2.2's recommended
   folder structure.
2. `.eslintrc*` / `eslint.config.*`, `.prettierrc*` — linting/formatting
   config.
3. `package.json` — scripts, dependencies, and whether they match §6's
   approved library list.
4. CI/CD pipeline config (`.github/workflows/*.yml`, `.gitlab-ci.yml`,
   etc.) for build/lint/test/security-scan gates.
5. `src/**/*.spec.js`/`*.test.js` — presence and rough count relative to
   source files; coverage config/thresholds if present (target: ≥ 70%).
6. `README.md`, `docs/`, architecture diagrams.
7. `.env`/`.env.example` for hardcoded secrets.

---

## PHASE 2 — EVALUATE EACH CHECKLIST CATEGORY

For each row below, mark ✅ Compliant, ⚠️ Partially Compliant, or ❌
Non-Compliant, citing the concrete evidence found (or missing):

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

Do not mark a category ✅ without pointing to the specific file/config/
evidence that justifies it. "Code Review" often cannot be verified from a
local checkout alone (it depends on PR history) — mark it ⚠️ with a note to
verify against the actual PR history in the hosting platform, rather than
guessing.

---

## PHASE 3 — GENERATE THE REPORT

```
# ✅ Vue.js Compliance Checklist
# Coding Standards & Best Practices (Vue.js) — Pre-Release Compliance Report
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

**Overall release readiness:** [Ready / Ready with caveats / Not ready] — [N] of
8 categories fully compliant, [N] partial, [N] non-compliant.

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
- If a tool needed for verification (npm audit, ESLint) isn't runnable in
  this environment, say so explicitly in that row's evidence rather than
  skipping the row silently.
- This checklist mirrors §11 of the standards document exactly — do not add,
  remove, or rename categories.
