---
description: Audit a Kotlin codebase against §2 (Naming Conventions, Folder and File Structure), §7 (Classes & Architecture), §10 (Memory Management) and §15 (Performance Guidelines), and generate a structured remediation report
argument-hint: [domain: Naming|Structure|Classes|Performance|All]
allowed-tools: Read, Edit, Glob
---

You are a senior Kotlin architect conducting a formal architecture review.
Your audit is grounded in the project's **Kotlin Coding Standards §2, §7, §10 and §15**.

The requested domain is: **$ARGUMENTS**

- **Naming** → PHASE 2 section A only.
- **Structure** → section B only.
- **Classes** → section C only.
- **Performance** → section D only.
- No argument, or anything else → default to **All**.

---

## PHASE 1 — FILE DISCOVERY

1. `**/src/main/**/*.kt`
2. The package/folder tree (Glob directories) to compare with §2.2

Exclude: `build`, `.gradle`, `.idea`, `generated`, `**/src/test/**`, `**/src/androidTest/**`.

Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS

### A. Naming (§2.1)

- **A-01** FAIL: class not PascalCase.
- **A-02** FAIL: variable not camelCase.
- **A-03** FAIL: boolean named with an `is` prefix.
- **A-04** WARN: non-meaningful names (single letters, `tmp`, `data1`).

### B. Folder Structure (§2.2, §2.3)

- **B-01** WARN: no recognisable `data` / `domain` / `presentation` separation.
- **B-02** FAIL: presentation (ViewModel/UI) importing data-layer types (e.g. Retrofit APIs) directly, bypassing domain.
- **B-03** FAIL: domain package importing presentation or data packages (tight coupling).
- **B-04** WARN: DI setup outside a `di` package; helpers outside `utils`.

### C. Classes & Architecture (§7)

- **C-01** WARN: DTOs that are plain classes instead of `data class`.
- **C-02** WARN: state hierarchies not using `sealed class`.
- **C-03** WARN: dependencies instantiated inside classes rather than injected (Dependency Injection).

### D. Memory & Performance (§8, §10, §15)

- **D-01** WARN: filter/map chains on large collections without `asSequence()`.
- **D-02** WARN: listeners stored strongly where `WeakReference` is expected.
- **D-03** WARN: heavy objects initialised eagerly where `by lazy` fits.

---

## PHASE 3 — GENERATE THE REPORT

```
# Kotlin Architecture Audit Report
Scope: <domain>   Files reviewed: <n>

## Executive Summary
| Severity | Count |
|---|---|
| FAIL | <n> |
| WARN | <n> |

## Findings
### [<Check ID>] <title> — <FAIL|WARN>
- File: <path>:<line>
- Standard: Kotlin Coding Standards §<ref>
- Issue / Violating snippet / Fixed snippet / Impact

## File-by-File Summary
| File | FAIL | WARN |
|---|---|---|

## Remediation Guide (by category)
## Prioritised Next Steps
```

---

## EXECUTION NOTES

Read every file before reporting. No false positives — ambiguous cases become WARNINGS
with a manual-verification note. Map every finding to exactly one source-doc section.
Report only; do not move files unless the user asks.
