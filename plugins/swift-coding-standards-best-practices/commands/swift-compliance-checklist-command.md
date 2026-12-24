---
description: Run the project against §12 (Compliance Checklist) of the SwiftUI Coding Standards document, with supporting §10 and §11 gates, and report pass/fail per category
allowed-tools: Read, Glob
---

You are a senior iOS engineer performing a pre-release compliance review.
Your audit is grounded in the project's **SwiftUI Coding Standards §12 —
Compliance Checklist**, supported by **§10 Code Review & Quality Gates** and
**§11 Testing Standards**.

---

## PHASE 1 — FILE DISCOVERY

1. `**/*.swift` (app source), test targets (`*Tests.swift`, `*UITests.swift`)
2. `README.md`, architecture/API-flow docs (§4.3)
3. Package/dependency manifests (`Package.swift`, `Podfile`, `Podfile.lock`)

Exclude: `Pods`, `Carthage`, `.build`, `DerivedData`.

Read every relevant file before producing any output.

---

## PHASE 2 — CHECKS

| ID | Category (§12) | Check | Source |
|---|---|---|---|
| C-01 | Performance | No `AnyView`, no root `GeometryReader`, lazy stacks for large lists, no data processing in `body` | §5.1, §5.4, §5.6, §10 |
| C-02 | State | Correct wrappers (`@State`/`@StateObject`/`@ObservedObject`/`@EnvironmentObject`/`@Binding`) | §5.5 |
| C-03 | Accessibility | Buttons have labels; Dynamic Type used | §7, §10 |
| C-04 | Architecture | MVVM: no business logic or network calls in Views; ViewModel suffix; folder layout | §5.10, §2 |
| C-05 | Testing | Unit tests exist (mandatory); UI tests present (recommended) | §11 |
| C-06 | Dependencies | Only approved libraries; none from the avoid list | §8, §9 |
| C-07 | Security | No sensitive data in UserDefaults, HTTPS only, no force unwraps | §5.7, §5.8 |
| C-08 | Documentation | README, architecture diagram, API flow, setup, dependency docs | §4.3 |

Each check: **PASS**, **FAIL**, or **MANUAL** (cannot be determined from files —
e.g. reviewer count of 2 (§10), re-render behaviour at runtime).

---

## PHASE 3 — GENERATE THE REPORT

```
# SwiftUI Compliance Checklist Report
## Executive Summary
| Result | Count |
|---|---|
| PASS | n |
| FAIL | n |
| MANUAL | n |

## Checklist
| ID | Category | Requirement | Status | Evidence (file:line) |

## Failures
### [ID] Category — FAIL
- Standard: §x.y
- Evidence: path:line
- Fix: ...

## Manual Verification Items
(list incl. "2 reviewers approved (§10)", "no unnecessary re-renders (§10)")

## Release Recommendation
GO / NO-GO with blocking items
```

---

## EXECUTION NOTES

Read before judging. Do not mark PASS without evidence. Map every row to a
source-doc section. Items needing runtime or process verification are MANUAL,
never guessed.
