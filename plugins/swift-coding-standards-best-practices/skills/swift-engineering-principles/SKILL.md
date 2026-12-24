---
name: swift-engineering-principles
description: >
  Apply this skill when starting or reviewing any SwiftUI iOS code and you need
  the team's core principles, mandatory standards, or recommended practices.
  Use it when a user asks "what are our SwiftUI standards?", "what is mandatory
  vs recommended?", "what rules must every SwiftUI PR follow?", or when
  reviewing a SwiftUI change for overall standards compliance.
---

# SwiftUI Engineering Principles & Mandatory Standards

Covers: core engineering principles, mandatory standards, and recommended
practices — mapped to §1.3, §1.4 and §1.5 of the SwiftUI Coding Standards
document. Architecture details may vary by client; in that case discuss with the
Practice Head (§5 preamble).

---

## §1.3 Core Engineering Principles

| Principle | What it means when writing code |
|---|---|
| Declarative UI | The UI is a function of state; never mutate views imperatively |
| Performance | Minimise re-renders |
| Modularity | Small, reusable views |
| Predictability | State drives the UI |
| Accessibility | Inclusive design for every user |

---

## §1.4 Mandatory Coding Standards

| # | Rule | Detail skill |
|---|---|---|
| a | Avoid `AnyView` | swift-view-composition-layout |
| b | No heavy logic inside `init()` | swift-state-lifecycle-mvvm |
| c | No direct network calls in Views | swift-state-lifecycle-mvvm |
| d | Use `.task` instead of `.onAppear` | swift-state-lifecycle-mvvm |
| e | Use proper state wrappers (`@State`, `@StateObject`) | swift-state-lifecycle-mvvm |
| f | Avoid deeply nested layouts | swift-view-composition-layout |
| g | Ensure accessibility compliance | swift-accessibility |

```swift
// ❌ Violates (a), (c), (d)
AnyView(Text("Hi")).onAppear { URLSession.shared.dataTask(with: url).resume() }

// ✅
Text("Hi").task { await viewModel.load() }
```

---

## §1.5 Recommended Practices

- Use ViewModels (MVVM).
- Keep Views lightweight.
- Use modifiers effectively.
- Optimise rendering.

---

### Engineering Principles Checklist (per PR)

| Check | Status |
|---|---|
| No `AnyView` (§1.4a) | ☐ |
| `init()` has no heavy logic (§1.4b) | ☐ |
| Views make no network calls (§1.4c) | ☐ |
| `.task` used for async work (§1.4d) | ☐ |
| Correct state wrappers used (§1.4e) | ☐ |
| Layouts not deeply nested (§1.4f) | ☐ |
| Accessibility implemented (§1.4g) | ☐ |
| ViewModels used, Views lightweight (§1.5) | ☐ |
