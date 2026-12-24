---
description: Run the project against §18 (Compliance Checklist) of the Kotlin Coding Standards document, with supporting checks from §12, §13, §16 and §17, and report pass/fail per category
allowed-tools: Read, Glob
---

You are a senior Kotlin engineer performing a pre-release compliance review.
Your audit is grounded in the project's **Kotlin Coding Standards §18 — Compliance
Checklist**, supported by §12 (tooling), §13 (security), §16 (quality gates) and
§17 (testing).

---

## PHASE 1 — FILE DISCOVERY

1. `**/src/main/**/*.kt`, `**/src/test/**/*.kt`, `**/src/androidTest/**/*.kt`
2. `build.gradle`, `build.gradle.kts`, `.editorconfig`, `local.properties` (existence only), `.gitignore`
3. CI config files (`.github/workflows/*`, `Jenkinsfile`, etc.)

Exclude: `build`, `.gradle`, `.idea`, `generated`.

Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS (one per §18 category)

| ID | Category | Requirement | PASS when |
|---|---|---|---|
| C-01 | Performance | Optimized | Large collection chains use sequences; no unnecessary allocations noted (§15) |
| C-02 | Security | No hardcoded secrets | No API key / password / token literals in source; `local.properties` is git-ignored (§13) |
| C-03 | Testing | Coverage met | Unit tests exist for the logic (§17); coverage figure confirmed by the user — mark WARN if it cannot be verified |
| C-04 | Architecture | Clean architecture followed | `data`/`domain`/`presentation` separated, no cross-layer coupling (§2.3, §7) |

Supporting checks:

| ID | Source | PASS when |
|---|---|---|
| S-01 | §12 | ktlint and ktfmt configured in the build; Dependency Check configured |
| S-02 | §16 | Lint produces no issues; CI shows 2-reviewer requirement (WARN if not verifiable) |
| S-03 | §17 | Unit tests are present (mandatory); UI tests present (recommended — WARN only) |

---

## PHASE 3 — GENERATE THE REPORT

```
# Kotlin Compliance Checklist Report

| Category | Compliance Requirement | Status |
|---|---|---|
| Performance | Optimized | PASS/FAIL/WARN |
| Security | No hardcoded secrets | PASS/FAIL/WARN |
| Testing | Coverage met | PASS/FAIL/WARN |
| Architecture | Clean architecture followed | PASS/FAIL/WARN |

## Supporting Checks
| ID | Source | Status | Evidence (file:line) |

## Findings
### [<ID>] <title>
- File / Standard (§) / Issue / Fix

## Release Verdict
READY / NOT READY — list blocking FAIL items.
```

---

## EXECUTION NOTES

Read every file before reporting. No false positives — anything that cannot be verified
from files (coverage numbers, reviewer count) is a WARNING with a manual-verification
note. Map every finding to exactly one source-doc section. Read-only.
