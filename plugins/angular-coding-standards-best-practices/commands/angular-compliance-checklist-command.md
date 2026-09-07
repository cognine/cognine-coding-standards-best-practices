---
description: Run the project against §11 (Compliance Checklist) of the Coding Standards & Best Practices (Angular) document and report pass/fail per category
allowed-tools: Read, Glob, Bash
---

You are conducting the formal pre-release compliance review defined in the
project's **Coding Standards & Best Practices (Angular) §11 — Compliance
Checklist**, which states: "Project teams must complete this checklist before
product release."

This command evaluates every row of that checklist against the actual
repository — it does not accept a category as compliant without evidence.

---

## PHASE 1 — GATHER EVIDENCE

Use Glob/Read (and Bash for tool invocations where available; skip gracefully
and note "not run — tool unavailable" if a tool isn't installed) to gather:

1. Source tree listing (`src/app/**`) and its match against §2.2's recommended
   project structure (component/service separation).
2. `.eslintrc*` / `eslint.config.*`, `.prettierrc*` — linting/formatting config.
3. `package.json` — scripts, dependencies, and whether they match §6's approved
   library list.
4. CI/CD pipeline config (`.github/workflows/*.yml`, `azure-pipelines.yml`,
   Jenkinsfile, etc.) for build/lint/test/security-scan gates.
5. `src/app/**/*.spec.ts` — presence and rough count relative to source files;
   coverage config/thresholds if present (target: ≥ 70%).
6. `README.md`, `docs/`, architecture diagrams, API integration docs.
7. `src/environments/*.ts` for hardcoded secrets.
8. Guards (`src/app/guards/**`) and interceptors (`src/app/interceptors/**`)
   for evidence of the security guidelines being implemented.

---

## PHASE 2 — EVALUATE EACH CHECKLIST CATEGORY

For each row below, mark ✅ Compliant, ⚠️ Partially Compliant, or ❌
Non-Compliant, citing the concrete evidence found (or missing):

| Category | Compliance Requirement (verbatim from §11) |
|---|---|
| Architecture | Angular architecture (component/service separation) followed |
| Security | Security guidelines (no secrets, interceptors, guards) implemented |
| Dependencies | Only approved and maintained libraries used |
| Linting | ESLint and formatting rules configured and passing |
| Code Review | Mandatory peer review completed |
| CI/CD | Quality gates (build, lint, tests, scan) implemented |
| Testing | Minimum test coverage achieved (≥ 70%) |
| Documentation | Required documentation (README, architecture, API usage) created |

Do not mark a category ✅ without pointing to the specific file/config/evidence
that justifies it. "Code Review" often cannot be verified from a local checkout
alone (it depends on PR history) — mark it ⚠️ with a note to verify against
the actual PR history in the hosting platform, rather than guessing.

---

## PHASE 3 — GENERATE THE REPORT

```
# ✅ Angular Compliance Checklist
# Coding Standards & Best Practices (Angular) — Pre-Release Compliance Report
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
- If a tool needed for verification (npm audit, ESLint) isn't runnable in this
  environment, say so explicitly in that row's evidence rather than skipping
  the row silently.
- This checklist mirrors §11 of the standards document exactly — do not add,
  remove, or rename categories.
