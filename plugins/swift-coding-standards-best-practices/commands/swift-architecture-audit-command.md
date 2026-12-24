---
description: Audit a SwiftUI codebase against §2.3, §5.1–§5.6, §5.10 and §6 (architecture, view identity, lifecycle, memory, layout, state, performance, MVVM, animation) and generate a structured remediation report
argument-hint: [area: ViewIdentity|Lifecycle|State|Layout|MVVM|All]
allowed-tools: Read, Edit, Glob
---

You are a senior iOS/SwiftUI engineer conducting a formal architecture review.
Your audit is grounded in the project's **SwiftUI Coding Standards §2.3, §5.1–§5.6,
§5.10 and §6**.

The requested area is: **$ARGUMENTS**

- **ViewIdentity** → PHASE 2 section A only.
- **Lifecycle** → section B only.
- **State** → section C only.
- **Layout** → section D only.
- **MVVM** → section E only.
- No argument, or anything else → **All**.

---

## PHASE 1 — FILE DISCOVERY

1. `**/*.swift` under the app source root
2. Folder layout of `Views/`, `ViewModels/`, `Models/`, `Services/`, `Components/`

Exclude: `Pods`, `Carthage`, `.build`, `DerivedData`, `*Tests.swift`, `*UITests.swift`.

Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS

### A. View Identity (§5.1, §3)
- **A-01 AnyView (FAIL).** Any use of `AnyView`.
- **A-02 if/else swapping stateful views (WARN).** `if/else` in `body` that swaps views holding state; suggest ZStack + opacity.
- **A-03 Multiple return types without @ViewBuilder (WARN).**

### B. Lifecycle (§5.2, §1.4b/d)
- **B-01 Logic in init() (FAIL).** `init` calling `URLSession`, `Task {}`, fetch/load or `await`.
- **B-02 .onAppear launching async work (FAIL).** Should be `.task`.
- **B-03 Combine in .onAppear (WARN).** Publisher handling should use `.onReceive`.

### C. State (§5.5, §1.4e)
- **C-01 @ObservedObject creating its own object (FAIL).** Owned VM must be `@StateObject`.
- **C-02 @EnvironmentObject for local data (WARN).**
- **C-03 Excess @Published (WARN).** Properties never read by views.
- **C-04 Memory (§5.3).** Escaping closures capturing `self` strongly in ViewModels (WARN); static View instances (FAIL).

### D. Layout & Performance (§5.4, §5.6, §6)
- **D-01 Root GeometryReader (FAIL).**
- **D-02 Non-lazy stacks over large collections (WARN).** `VStack { ForEach(largeArray) }`.
- **D-03 Excess Spacer / deeply nested stacks (WARN).**
- **D-04 Global `.animation()` without value (FAIL).**
- **D-05 Data processing in `body` (WARN).** sort/filter/map in views; belongs in ViewModels.

### E. MVVM (§5.10, §1.4c, §2.3)
- **E-01 Network calls in Views (FAIL).**
- **E-02 Business logic in Views (FAIL).**
- **E-03 ViewModel naming (WARN).** `ObservableObject` classes lacking `ViewModel` suffix (§2.1).
- **E-04 Folder placement (WARN).** Files not in the §2.2 folders.

Ambiguous cases are WARNINGS with a manual-verification note.

---

## PHASE 3 — GENERATE THE REPORT

```
# SwiftUI Architecture Audit Report
## Executive Summary
| Area | FAIL | WARN | PASS |
|---|---|---|---|
| A View Identity | n | n | n |
| B Lifecycle | n | n | n |
| C State | n | n | n |
| D Layout & Performance | n | n | n |
| E MVVM | n | n | n |

## Findings
### [ID] Title — FAIL|WARN
- File: path:line
- Standard: SwiftUI Coding Standards §x.y
- Issue: ...
- Violating code: ```swift ... ```
- Fixed code: ```swift ... ```
- Impact: ...

## File-by-File Summary
| File | FAIL | WARN |
## Remediation Guide (grouped by pattern)
## Prioritised Next Steps (sprint plan: FAIL first, then WARN)
```

---

## EXECUTION NOTES

Read every file before reporting. No false positives — ambiguous cases become
WARNINGS. Map every finding to exactly one source-doc section. Architecture may
vary by client (§5 preamble): note that deviations need Practice Head discussion.
