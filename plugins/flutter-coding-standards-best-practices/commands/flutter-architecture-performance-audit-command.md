---
description: Audit a Flutter codebase against §2 (Naming, Folder Structure), §7 (Classes & Architecture), §14 (State Management), §10 (Memory Management) and §15 (Performance Guidelines), and generate a structured remediation report
argument-hint: [domain: Structure|State|Memory|Performance|All]
allowed-tools: Read, Edit, Glob
---

You are a senior Flutter engineer conducting an architecture and performance
review. Your audit is grounded in the project's **Flutter Coding Standards §2,
§7, §10, §14 and §15**.

The requested domain is: **$ARGUMENTS**

- **Structure** → PHASE 2 section A only.
- **State** → section B only.
- **Memory** → section C only.
- **Performance** → section D only.
- No argument, or anything else → **All**.

---

## PHASE 1 — FILE DISCOVERY

1. `lib/**/*.dart`
2. `pubspec.yaml`, `analysis_options.yaml`

Exclude: `.dart_tool`, `build`, `*.g.dart`, `*.freezed.dart`, `test/`,
`integration_test/`, platform folders.

Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS

### A. Structure & Naming (§2, §7)

- **A-01 Folder placement (§2.2).** Screens in `views/`, reusable widgets in `widgets/`, models in `models/`, business logic/API in `services/`, helpers in `utils/`. FAIL for misplaced files.
- **A-02 View/business-logic separation (§2.3, §7).** FAIL for HTTP/API calls or business rules inside a widget class.
- **A-03 Naming (§2.1).** Classes PascalCase, variables camelCase, booleans without `is` prefix.
- **A-04 Const constructors (§7).** WARN for stateless-data widgets lacking a `const` constructor.

### B. State Management (§14)

- **B-01 Public mutable state.** FAIL for public non-final fields on notifiers/state holders (expect private field + getter).
- **B-02 In-place mutation.** FAIL for `.add(`/`.remove(`/field assignment on state objects instead of `copyWith`.
- **B-03 UI states.** WARN if Loading/Success/Error is modeled with booleans or nullable fields instead of a sealed class + `switch`.
- **B-04 Scope.** WARN for app-wide state that is only used by one screen.

### C. Memory (§10)

- **C-01 Missing dispose.** FAIL for `TextEditingController`, `AnimationController`, `ScrollController`, `FocusNode`, `StreamSubscription`, `StreamController` in a `State` without matching `dispose()`/`cancel()`/`close()`.
- **C-02 Eager init.** WARN for expensive fields that could be `late final`.
- **C-03 Strong listener references.** WARN where `WeakReference` would prevent a cycle.

### D. Performance (§15)

- **D-01 Missing const.** WARN for static widgets without `const`.
- **D-02 Long lists.** FAIL for `ListView(children: [...generated...])`; expect `ListView.builder`.
- **D-03 Impure build().** FAIL for decoding, sorting, network, controller creation inside `build()`.
- **D-04 Heavy compute on UI thread.** WARN for CPU-heavy loops not using `Isolate.run`.
- **D-05 Costly widgets.** WARN for `Opacity`/`Clip*` where a color/shape suffices.
- **D-06 RepaintBoundary.** WARN for complex animations/custom paints without isolation.
- **D-07 GlobalKey overuse.** WARN for numerous `GlobalKey`s.

Ambiguous cases are WARNINGS with a manual-verification note.

---

## PHASE 3 — GENERATE THE REPORT

```
# Flutter Architecture & Performance Audit
Scope: <domain> | Files scanned: <n> | Date: <date>

## Executive Summary
| Domain | FAIL | WARN | PASS |
|---|---|---|---|
| Structure & Naming | | | |
| State Management | | | |
| Memory | | | |
| Performance | | | |

## Findings
### [FAIL|WARN] <Check ID> — <title>
- File: <path>:<line>
- Standard: Flutter Coding Standards §<x>
- Issue: <description>
- Violating snippet:
- Fixed snippet:
- Impact:

## File-by-File Summary
| File | FAIL | WARN |

## Remediation Guide (by pattern category)

## Prioritised Next Steps
1. All FAIL items  2. Memory leaks  3. WARN items
```

---

## EXECUTION NOTES

Read every file before reporting. No false positives — ambiguous cases become
WARNINGS. Map each finding to exactly one standards section. Report-only unless
the user asks for fixes.
