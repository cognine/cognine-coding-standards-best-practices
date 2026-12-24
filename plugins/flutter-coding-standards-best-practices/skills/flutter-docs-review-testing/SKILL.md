---
name: flutter-docs-review-testing
description: >
  Apply this skill when documenting Flutter code, preparing a pull request, or
  planning tests and release readiness. Use it when a user asks how to comment
  Dart code, when to write /// doc comments, what project documentation is
  required, how many reviewers a PR needs, what testing is mandatory, or what the
  release compliance checklist contains. Also trigger when reviewing comments,
  PR readiness, or test coverage.
---

# Flutter Documentation, Code Review, Testing & Compliance

Covers: commenting/documentation, review quality gates, testing, compliance
checklist — mapped to §4, §16, §17 and §18 of the Flutter Coding Standards document.

---

## Inline comments (§4.1)

- Comment only when intent is not obvious; explain *why*, not *what*.
- No redundant comments; delete commented-out code before merging; keep comments current.

```dart
// ❌
// increment counter
count++;
// final old = 5;
// ✅
// Retry once: the backend drops the first request after token refresh.
```

## Doc comments (§4.2)

Use `///` for classes and methods, focused on why the code exists.

```dart
/// Caches user sessions so screens can render without a network round trip.
class SessionCache { ... }
```

## Project-level documentation (§4.3)

Architecture diagrams, API contracts, setup instructions, README, dependency documentation.

## Code review quality gates (§16)

| Requirement | Standard |
|---|---|
| Reviewers | 2 |
| Performance | Optimized |
| Code quality | No lint issues |

## Testing (§17)

| Test type | Requirement |
|---|---|
| Unit | Mandatory |
| UI | Recommended |

## Compliance checklist before release (§18)

| Category | Requirement |
|---|---|
| Performance | Optimized |
| Security | No hardcoded secrets |
| Testing | Coverage met |
| Architecture | Clean architecture followed |

---

### Docs / Review / Testing Checklist (per PR)

| Check | Status |
|---|---|
| Comments explain why, none redundant (§4.1) | ☐ |
| No commented-out code (§4.1) | ☐ |
| `///` docs on classes and methods (§4.2) | ☐ |
| Project docs present and current (§4.3) | ☐ |
| 2 reviewers approved (§16) | ☐ |
| No lint issues (§16) | ☐ |
| Unit tests written (§17) | ☐ |
| UI tests considered (§17) | ☐ |
| §18 compliance rows all satisfied | ☐ |
