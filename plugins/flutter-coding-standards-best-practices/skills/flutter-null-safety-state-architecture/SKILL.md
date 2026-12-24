---
name: flutter-null-safety-state-architecture
description: >
  Apply this skill when writing or reviewing Flutter code that deals with null
  safety, error handling, class/architecture design, or state management. Use
  it when a user asks how to avoid the ! operator, how to model Loading/Success/
  Error UI states, how to update state with copyWith, whether to use Provider,
  Riverpod or Bloc, or how to separate views from business logic. Also trigger
  when reviewing a Flutter PR for state mutation or layering problems.
---

# Flutter Null Safety, Architecture & State Management

Covers: null safety, classes & architecture, state management — mapped to §5,
§7 and §14 of the Flutter Coding Standards document (plus the null-safety and
sealed-class rules in the unnumbered "Mandatory Coding Standards").

---

## Null safety (§5)

Avoid `!` unless absolutely certain; prefer `?.` and `??`.

```dart
// ❌
final len = name!.length;
// ✅
final len = name?.length ?? 0;
```

## Classes & architecture (§7)

- Use `const` constructors for widgets that never change state.
- Keep views strictly separate from business logic (services) — Clean Architecture.

```dart
// ❌ network call inside a widget
class UserView extends StatelessWidget {
  Widget build(BuildContext c) { http.get(url); ... }
}
// ✅ view calls a service
class UserView extends StatelessWidget {
  const UserView({super.key, required this.service});
  final UserService service;
}
```

## State management (§14)

| Rule | Detail |
|---|---|
| Encapsulate | Private backing variable + public getter |
| Immutable updates | New instance via `copyWith`, never mutate |
| Tooling | `ValueNotifier`, `ChangeNotifier`, or Riverpod/Bloc |
| UI states | Loading / Success / Error via sealed classes + `switch` expressions |
| Scope | Keep state as local as possible |

```dart
// ❌
class Counter extends ChangeNotifier { int value = 0; }
state.items.add(x);
// ✅
class Counter extends ChangeNotifier {
  int _value = 0;
  int get value => _value;
}
state = state.copyWith(items: [...state.items, x]);

sealed class UserState {}
class UserLoading extends UserState {}
class UserSuccess extends UserState { UserSuccess(this.user); final User user; }
class UserError extends UserState { UserError(this.message); final String message; }

Widget view(UserState s) => switch (s) {
  UserLoading() => const CircularProgressIndicator(),
  UserSuccess(:final user) => Text(user.name),
  UserError(:final message) => Text(message),
};
```

---

### Null Safety / Architecture / State Checklist (per PR)

| Check | Status |
|---|---|
| No `!`; `?.` / `??` used (§5) | ☐ |
| `const` constructors on static widgets (§7) | ☐ |
| Views contain no business logic/API calls (§7) | ☐ |
| State exposed via getters, backing fields private (§14) | ☐ |
| State updated with `copyWith` (§14) | ☐ |
| Loading/Success/Error via sealed class + switch (§14) | ☐ |
| State scoped as locally as possible (§14) | ☐ |
