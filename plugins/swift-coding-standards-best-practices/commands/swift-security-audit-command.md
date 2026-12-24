---
description: Audit a SwiftUI codebase against §5.7 (Secure Coding Expectations) and §5.8 (Error Handling Standards), and generate a structured remediation report
argument-hint: [domain: Storage|Network|Optionals|Errors|All]
allowed-tools: Read, Edit, Glob
---

You are a senior iOS security engineer conducting a formal security review.
Your audit is grounded in the project's **SwiftUI Coding Standards §5.7 — Secure
Coding Expectations** and **§5.8 — Error Handling Standards**.

The requested domain is: **$ARGUMENTS**

- **Storage** → section A only. **Network** → section B only.
- **Optionals** → section C only. **Errors** → section D only.
- No argument, or anything else → **All**.

---

## PHASE 1 — FILE DISCOVERY

1. `**/*.swift` under the app source root
2. `Info.plist` (App Transport Security settings)

Exclude: `Pods`, `Carthage`, `.build`, `DerivedData`, `*Tests.swift`, `*UITests.swift`.

Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS

### A. Storage & Secrets (§5.7)
- **A-01 Sensitive data in UserDefaults (FAIL).** password/token/secret/credential values written via `UserDefaults`.
- **A-02 Hardcoded API key/secret (FAIL).** Literal key assigned in source.
- **A-03 No Keychain usage (WARN).** Sensitive data handled with no Keychain reference anywhere.

### B. Network (§5.7)
- **B-01 Plain http:// URL (FAIL).** Exclude localhost.
- **B-02 ATS disabled (WARN).** `NSAllowsArbitraryLoads` true in `Info.plist`.
- **B-03 Unvalidated user input sent to API (WARN).** Input passed through without validation.

### C. Optionals (§5.7, §5.8)
- **C-01 Force unwrap `!` / `as!` (FAIL).**
- **C-02 Implicitly unwrapped optional declarations (WARN).**

### D. Error Handling (§5.8)
- **D-01 Async call without do-catch (FAIL).** `try await` outside a `do`/throwing context that surfaces the error.
- **D-02 Swallowed error (WARN).** `try?` discarding failures with no user feedback.
- **D-03 Technical error shown to user (WARN).** `error.localizedDescription` rendered directly.
- **D-04 No error logging (WARN).** `catch` blocks that neither log nor report.

---

## PHASE 3 — GENERATE THE REPORT

```
# SwiftUI Security & Error Handling Audit Report
## Executive Summary
| Domain | FAIL | WARN | PASS |
|---|---|---|---|
| A Storage & Secrets | n | n | n |
| B Network | n | n | n |
| C Optionals | n | n | n |
| D Error Handling | n | n | n |

## Findings
### [ID] Title — FAIL|WARN
- File: path:line
- Standard: SwiftUI Coding Standards §5.7 | §5.8
- Issue: ...
- Violating code: ```swift ... ```
- Fixed code: ```swift ... ```
- Impact: ...

## File-by-File Summary
| File | FAIL | WARN |
## Remediation Guide (by pattern: Keychain migration, HTTPS, guard/if-let, do-catch)
## Prioritised Next Steps
```

---

## EXECUTION NOTES

Read every file before reporting. No false positives — ambiguous cases become
WARNINGS with a manual-verification note. Map every finding to exactly one
source-doc section. Never print secret values in the report; redact them.
