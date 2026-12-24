---
name: swift-commenting-documentation
description: >
  Apply this skill when writing or reviewing comments and documentation in
  Swift/SwiftUI code: inline comments, /// doc comments for Views and
  ViewModels, commented-out code, README/architecture/API-flow documentation.
  Trigger on "should I comment this?", "how do I document a ViewModel?",
  "what docs must a project have?".
---

# SwiftUI Commenting & Documentation Standards

Covers: inline commenting, View/ViewModel documentation, project-level
documentation — mapped to §4.1, §4.2 and §4.3 of the SwiftUI Coding Standards
document.

---

## §4.1 Inline Commenting

- Comment only when intent is not obvious.
- Explain *why*, not *what*.
- No redundant comments that repeat code.
- Remove commented-out code before merging.
- Keep comments updated with code changes.

```swift
// ❌
// set loading to true
isLoading = true
// let old = fetchOld()

// ✅
// Delay the spinner so quick responses don't flash it
isLoading = true
```

## §4.2 View & ViewModel Documentation

- Every reusable View has a brief description.
- ViewModels document purpose, data flow and dependencies.
- Public properties and methods are documented.
- Use Swift documentation comments (`///`).

```swift
/// Shows a user's avatar and name. Reusable in list rows and headers.
struct UserBadgeView: View { ... }

/// Purpose: drives the profile screen.
/// Data flow: UserService -> `user` -> ProfileView.
/// Dependencies: UserService.
final class ProfileViewModel: ObservableObject {
    /// The loaded user, or nil while loading.
    @Published private(set) var user: User?
}
```

## §4.3 Project-Level Documentation

Every project includes: architecture diagrams (MVVM structure), API flow
documentation, setup instructions, a README, and dependency documentation.

---

### Documentation Checklist (per PR / project)

| Check | Status |
|---|---|
| Comments only where intent is non-obvious; explain why (§4.1) | ☐ |
| No redundant or stale comments (§4.1) | ☐ |
| No commented-out code (§4.1) | ☐ |
| Reusable Views have a description (§4.2) | ☐ |
| ViewModels document purpose, data flow, dependencies (§4.2) | ☐ |
| Public members documented with `///` (§4.2) | ☐ |
| Architecture diagram, API flow docs, setup, README, dependency docs exist (§4.3) | ☐ |
