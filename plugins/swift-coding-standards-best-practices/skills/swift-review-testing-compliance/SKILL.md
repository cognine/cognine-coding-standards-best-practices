---
name: swift-review-testing-compliance
description: >
  Apply this skill before raising a PR or releasing a SwiftUI iOS app: code
  review quality gates (reviewers, re-renders, accessibility), testing
  requirements (unit/UI), and the release compliance checklist. Trigger on "is
  this ready for review/release?", "what tests are required?", "how many
  reviewers?", "run the compliance checklist".
---

# SwiftUI Code Review, Testing & Compliance

Covers: code review quality gates, testing standards, compliance checklist —
mapped to §10, §11 and §12 of the SwiftUI Coding Standards document. Teams must
complete these checklists before product release.

---

## §10 Code Review & Quality Gates

| Requirement | Standard |
|---|---|
| Reviewers | 2 |
| Performance | No unnecessary re-renders |
| Accessibility | Mandatory |

## §11 Testing Standards

| Test Type | Requirement |
|---|---|
| Unit Testing | Mandatory |
| UI Testing | Recommended |

(§1.2 also lists snapshot testing among the covered testing strategies.)

## §12 Compliance Checklist

| Category | Requirement |
|---|---|
| Performance | Optimized |
| State | Proper usage |
| Accessibility | Implemented |
| Architecture | MVVM followed |

---

### Review / Release Checklist

| Check | Status |
|---|---|
| Two reviewers approved (§10) | ☐ |
| No unnecessary re-renders (§10) | ☐ |
| Accessibility implemented (§10, §12) | ☐ |
| Unit tests written and passing (§11) | ☐ |
| UI tests added where recommended (§11) | ☐ |
| Performance optimised (§12) | ☐ |
| State wrappers used properly (§12) | ☐ |
| MVVM followed (§12) | ☐ |
