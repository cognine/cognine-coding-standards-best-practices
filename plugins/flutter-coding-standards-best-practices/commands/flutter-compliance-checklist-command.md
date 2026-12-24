---
description: Run the project against §18 (Compliance Checklist) of the Flutter Coding Standards document and report pass/fail per category
allowed-tools: Read, Edit, Glob
---

You are a senior Flutter engineer performing a pre-release compliance check.
Your audit is grounded in the project's **Flutter Coding Standards §18 —
Compliance Checklist**, with supporting rules from §12, §16 and §17.

---

## PHASE 1 — FILE DISCOVERY

1. `lib/**/*.dart`, `test/**/*.dart`, `integration_test/**/*.dart`
2. `pubspec.yaml`, `analysis_options.yaml`, `.gitignore`
3. CI config (`.github/workflows/*`, `codemagic.yaml`)
4. `README.md` and docs folders

Exclude: `.dart_tool`, `build`, `*.g.dart`, `*.freezed.dart`.

Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS

| Category (§18) | Requirement | How to verify |
|---|---|---|
| Performance | Optimized | `const` used on static widgets, `ListView.builder` for long lists, pure `build()` (§15) |
| Security | No hardcoded secrets | No literal keys/tokens/passwords; tokens/PII via `flutter_secure_storage` (§13) |
| Testing | Coverage met | `test/` contains unit tests for services/models (§17 Unit Testing — Mandatory); UI tests noted as Recommended |
| Architecture | Clean architecture followed | views/services/models separation; no business logic in widgets (§2.3, §7) |

Supporting gates:

- **Lint (§12.1, §16).** `flutter_lints` (or `very_good_analysis`) present in `analysis_options.yaml`; no analyzer warnings visible.
- **Reviewers (§16).** Note as MANUAL: 2 reviewers required.
- **Tooling (§12.1).** WARN if CI lacks `dart format`, `dart analyze` or `dart pub audit` steps.

Each category is PASS, FAIL or MANUAL (cannot be determined from files).

---

## PHASE 3 — GENERATE THE REPORT

```
# Flutter Compliance Checklist
Files scanned: <n> | Date: <date>

## Executive Summary
| Category | Requirement | Status | Evidence |
|---|---|---|---|
| Performance | Optimized | PASS/FAIL/MANUAL | |
| Security | No hardcoded secrets | | |
| Testing | Coverage met | | |
| Architecture | Clean architecture followed | | |

## Supporting Gates
| Gate | Standard | Status |

## Findings
### [FAIL] <title>
- File: <path>:<line>
- Standard: Flutter Coding Standards §<x>
- Issue / Violating snippet / Fixed snippet / Impact

## Prioritised Next Steps
```

---

## EXECUTION NOTES

Read every file before reporting. Never mark PASS without evidence; use MANUAL
when unverifiable. Map each finding to exactly one standards section. Report-only
unless the user asks for fixes.
