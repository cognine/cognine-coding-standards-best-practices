---
name: swift-performance-memory
description: >
  Apply this skill when optimising or reviewing SwiftUI performance and memory:
  unnecessary re-renders, Equatable views, deep view hierarchies, drawingGroup,
  List for large data, retain cycles, [weak self] in closures, static Views,
  image loading/caching. Trigger on "my SwiftUI view is slow", "re-renders too
  much", "memory leak in ViewModel", or "retain cycle".
---

# SwiftUI Performance & Memory Management

Covers: memory management and performance optimisation — mapped to §5.3 and
§5.6 of the SwiftUI Coding Standards document (principle §1.3 "Minimize
re-renders").

---

## §5.3 Memory Management

- Use `[weak self]` in escaping closures.
- Avoid static View instances.
- Optimise image loading and caching.
- Prevent retain cycles in ViewModels.

```swift
// ❌
service.fetch { result in self.items = result }
// ✅
service.fetch { [weak self] result in self?.items = result }
```

## §5.6 Performance Optimization

- Use `Equatable` for heavy views.
- Avoid deep view hierarchies.
- Use `.drawingGroup()` for GPU rendering.
- Use `List` for large datasets.
- Pre-process data in ViewModels, not Views.

```swift
// ❌ sorting in body
var body: some View { List(users.sorted { $0.name < $1.name }) { Row($0) } }
// ✅ ViewModel exposes sortedUsers, computed once
var body: some View { List(vm.sortedUsers) { Row($0) } }
```

---

### Performance & Memory Checklist (per PR)

| Check | Status |
|---|---|
| `[weak self]` in escaping closures (§5.3) | ☐ |
| No static View instances (§5.3) | ☐ |
| Image loading/caching optimised (§5.3) | ☐ |
| No retain cycles in ViewModels (§5.3) | ☐ |
| `Equatable` on heavy views (§5.6) | ☐ |
| View hierarchy shallow (§5.6) | ☐ |
| `.drawingGroup()` considered for GPU rendering (§5.6) | ☐ |
| `List` used for large datasets (§5.6) | ☐ |
| Data pre-processed in ViewModels (§5.6) | ☐ |
