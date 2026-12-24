---
name: flutter-engineering-naming
description: >
  Apply this skill when writing or reviewing Flutter/Dart code for naming,
  folder structure, syntax conventions, or the team's core engineering rules.
  Use it when a user asks how to name a class/variable/boolean, where a file
  belongs under lib/, whether to use final/const/var, how to format Dart code,
  or what the mandatory vs recommended Flutter standards are. Also trigger when
  reviewing a Flutter PR for naming, layout, or formatting issues.
---

# Flutter Engineering Principles, Naming & Structure

Covers: core principles, mandatory/recommended standards, naming, folder
structure, language/syntax rules, formatting — mapped to §1.3, "Mandatory Coding
Standards" (unnumbered heading in the source), §1.5, §2, §3 and §6 of the Flutter
Coding Standards document.

---

## Core principles (§1.3)

| Principle | What it means for Dart code |
|---|---|
| Readability | Prefer explicit types over `var` when the type is not obvious |
| Safety | Use sound null safety; avoid `!` |
| Immutability | Prefer `final` and `const` for data and widgets |
| Performance | `const` constructors reduce rebuilds |
| Modularity | Organize by feature for loose coupling |

---

## Mandatory standards (unnumbered "Mandatory Coding Standards")

- `final` for variables never reassigned; `const` for compile-time values.
- No `!`; use `?.` and `??`.
- Hardcoded strings, colors and constants live in utility or localization files.
- `async`/`await` for all asynchronous work.
- Dispose controllers and listeners.
- Sealed classes for state so every UI state is handled exhaustively.
- Zero `analysis_options.yaml` warnings before requesting review.

```dart
// ❌ mutable and untyped when it need not be
var title = 'Home';
// ✅
const title = 'Home'; // or: final String title = loadTitle();
```

## Recommended practices (§1.5)

Models with `fromJson`/`toJson` for DTOs; `=>` for simple functions; extension
methods for utilities; Streams for reactive/real-time data.

```dart
// ❌
int double(int x) { return x * 2; }
// ✅
int double(int x) => x * 2;
```

---

## Naming (§2.1)

| Element | Rule | Example |
|---|---|---|
| Classes | PascalCase | `UserRepository` |
| Variables | camelCase | `itemCount` |
| Booleans | Do not use an `is` prefix | `loading`, not `isLoading` |
| All names | Meaningful | — |

```dart
// ❌
bool isLoading = false;
// ✅
bool loading = false;
```

## Folder structure (§2.2, §2.3)

```
lib/
├── views/       // Screens and page-level widgets
├── widgets/     // Reusable UI components
├── models/      // Data models (POJOs/JSON parsing)
├── services/    // Business logic and API calls
├── utils/       // Common variables, constants, and helpers
└── main.dart    // Application entry point
```

Follow Clean Architecture, separate domain/data/presentation, avoid tight coupling.

---

## Language & syntax (§3)

- `final` for non-reassigned variables; `const` for compile-time constants and widgets.
- Avoid deep nesting: extract helper methods or smaller widget classes.

```dart
// ❌ one giant build() with nested Column/Row/Padding...
// ✅
Widget build(BuildContext context) => Column(children: [const _Header(), _Body(items: items)]);
```

## Formatting (§6)

2-space indentation; braces on the same line for definitions; consistent spaces
around operators (`=`, `+`, `-`). Run `dart format`.

---

### Engineering & Naming Checklist (per PR)

| Check | Status |
|---|---|
| `final`/`const` used wherever possible (§Mandatory, §3) | ☐ |
| No `!` operator (§Mandatory) | ☐ |
| No hardcoded strings/colors/constants in widgets (§Mandatory) | ☐ |
| `async`/`await` used (§Mandatory) | ☐ |
| Classes PascalCase, variables camelCase, no `is` booleans (§2.1) | ☐ |
| Files placed per `lib/` structure (§2.2, §2.3) | ☐ |
| Deep nesting flattened (§3) | ☐ |
| 2-space indent, brace/spacing rules followed (§6) | ☐ |
| Recommended practices considered (§1.5) | ☐ |
