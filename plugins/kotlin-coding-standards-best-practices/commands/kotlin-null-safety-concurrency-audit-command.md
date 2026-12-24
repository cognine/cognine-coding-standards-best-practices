---
description: Audit a Kotlin codebase against §1.4 (Mandatory Coding Standards), §5 (Null Safety & Error Handling), §9 (Concurrency & Coroutines) and §14 (State Management), and generate a structured remediation report
argument-hint: [domain: NullSafety|Concurrency|State|All]
allowed-tools: Read, Edit, Glob
---

You are a senior Kotlin engineer conducting a formal safety and concurrency review.
Your audit is grounded in the project's **Kotlin Coding Standards §1.4, §5, §9 and §14**.

The requested domain is: **$ARGUMENTS**

- **NullSafety** → run PHASE 2 section A only.
- **Concurrency** → run PHASE 2 section B only.
- **State** → run PHASE 2 section C only.
- No argument, or anything else → default to **All**.

---

## PHASE 1 — FILE DISCOVERY

1. `**/src/main/**/*.kt` (or the repo's actual source root)
2. `build.gradle`, `build.gradle.kts` (to confirm coroutines usage)

Exclude: `build`, `.gradle`, `.idea`, `generated`, `**/src/test/**`, `**/src/androidTest/**`.

Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS

### A. Null Safety & Error Handling (§1.4b, §5)

- **A-01 Non-null assertion.** FAIL on any `!!`.
- **A-02 Unguarded fallible call.** WARN on API/IO calls (e.g. `api.call()`) not wrapped in `runCatching` or an equivalent handler, noting the manual-verification need.
- **A-03 Missing default.** WARN on a safe call (`?.`) result used where an Elvis default (`?:`) is expected by the §5 pattern `s?.length ?: 0`.

### B. Concurrency & Coroutines (§1.4d, §1.4e, §1.4g, §9)

- **B-01 GlobalScope.** FAIL on any `GlobalScope` use.
- **B-02 Raw threads.** FAIL on `Thread(` / `thread { }`.
- **B-03 Unstructured launch.** WARN on `launch`/`async` created outside a `coroutineScope`, `supervisorScope` or lifecycle-bound scope.
- **B-04 Sequential awaits.** WARN on multiple `async` results awaited one by one where `awaitAll()` applies.

### C. State Management (§1.4f, §14)

- **C-01 Public MutableStateFlow.** FAIL on a non-private `MutableStateFlow` property; expect `private val _state` + `val state = _state.asStateFlow()`.
- **C-02 Direct state overwrite.** WARN on `_state.value = _state.value.copy(...)`; expect `_state.update { it.copy() }`.
- **C-03 Non-sealed UI state.** WARN on UI state modelled with loose flags instead of a `sealed class`.

---

## PHASE 3 — GENERATE THE REPORT

```
# Kotlin Safety & Concurrency Audit Report
Scope: <domain>   Files reviewed: <n>

## Executive Summary
| Severity | Count |
|---|---|
| FAIL | <n> |
| WARN | <n> |
| PASS checks | <n> |

## Findings
### [<Check ID>] <title>  — <FAIL|WARN>
- File: <path>:<line>
- Standard: Kotlin Coding Standards §<ref>
- Issue: <description>
- Violating snippet: ```kotlin ... ```
- Fixed snippet: ```kotlin ... ```
- Impact: <runtime risk>

## File-by-File Summary
| File | FAIL | WARN |
|---|---|---|

## Remediation Guide (by pattern)
<grouped by null safety / concurrency / state>

## Prioritised Next Steps
1. All FAIL items   2. WARN items   3. Re-run this command
```

---

## EXECUTION NOTES

Read every file before reporting. No false positives — ambiguous cases become WARNINGS
with a manual-verification note. Map every finding to exactly one source-doc section.
This audit is read-only unless the user asks for inline fixes.
