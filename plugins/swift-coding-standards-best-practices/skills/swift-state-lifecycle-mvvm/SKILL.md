---
name: swift-state-lifecycle-mvvm
description: >
  Apply this skill when choosing SwiftUI property wrappers (@State, @Binding,
  @StateObject, @ObservedObject, @EnvironmentObject), handling view lifecycle
  (init, .task, .onAppear, .onReceive, task cancellation), or deciding where
  API calls and business logic live (MVVM). Trigger on "where should this API
  call go?", "which property wrapper?", ".task or .onAppear?", or when reviewing
  Views containing business logic.
---

# SwiftUI State Management, Lifecycle & MVVM

Covers: lifecycle handling, state management, MVVM enforcement — mapped to
§1.4(b–e), §5.2, §5.5 and §5.10 of the SwiftUI Coding Standards document.

---

## §5.2 Lifecycle Handling

- No business logic inside `init()`.
- Use `.task` for async operations, not `.onAppear`.
- Use `.onReceive` for Combine publishers.
- Ensure async tasks are properly cancelled.

```swift
// ❌
init() { Task { await load() } }
.onAppear { Task { await vm.load() } }

// ✅
.task { await vm.load() }   // cancelled automatically when the view disappears
.onReceive(vm.publisher) { value in vm.handle(value) }
```

## §5.5 State Management

| Wrapper | Use for |
|---|---|
| `@State` | Local state |
| `@StateObject` | ViewModel owned by the view |
| `@ObservedObject` | Injected ViewModel |
| `@EnvironmentObject` | Global state |
| `@Binding` | Parent-child communication |

Also: avoid unnecessary `@Published` properties; keep state minimal and scoped.

```swift
// ❌ view creates its VM with @ObservedObject
@ObservedObject var vm = UserViewModel()
// ✅
@StateObject private var vm = UserViewModel()
```

## §5.10 MVVM Enforcement

MVVM is mandatory for scalable applications. Views must contain no business
logic and only render UI. ViewModels handle API calls, data transformation and
business rules. No direct network calls in Views (§1.4c).

```swift
// ❌ Views call the network
struct UsersView: View { func load() { URLSession.shared.dataTask(with: url).resume() } }
// ✅
@MainActor final class UsersViewModel: ObservableObject {
    @Published private(set) var users: [User] = []
    func load() async { users = (try? await service.fetchUsers()) ?? [] }
}
```

---

### State, Lifecycle & MVVM Checklist (per PR)

| Check | Status |
|---|---|
| `init()` free of business/async logic (§5.2) | ☐ |
| `.task` used for async work (§5.2) | ☐ |
| `.onReceive` used for Combine publishers (§5.2) | ☐ |
| Async tasks cancel properly (§5.2) | ☐ |
| Correct property wrapper per ownership (§5.5) | ☐ |
| `@Binding` for parent-child data (§5.5) | ☐ |
| No unnecessary `@Published`; state minimal/scoped (§5.5) | ☐ |
| Views have no business logic (§5.10) | ☐ |
| API calls/transforms/rules live in ViewModels (§5.10) | ☐ |
