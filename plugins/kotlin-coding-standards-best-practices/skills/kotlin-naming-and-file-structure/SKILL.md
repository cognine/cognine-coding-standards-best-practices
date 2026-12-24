---
name: kotlin-naming-and-file-structure
description: >
  Apply this skill when working on Kotlin projects that need guidance on naming
  (classes, variables, booleans) or on package/folder structure. Use it when a user
  asks how to name a class/variable/boolean, where a repository/use case/ViewModel/
  helper/DI module should live, or how to lay out a new Kotlin project. Also trigger
  when reviewing Kotlin code for naming violations, `is`-prefixed booleans, layer
  separation or tight coupling between data, domain and presentation.
---

# Kotlin Naming Conventions, Folder & File Structure

Covers: naming rules, recommended folder structure, folder-structure guidelines —
mapped to §2 (2.1–2.3) of the Kotlin Coding Standards document.

---

## §2.1 Naming Conventions

| Element | Convention | Example |
|---|---|---|
| Classes | PascalCase | `UserRepository` |
| Variables | camelCase | `itemCount` |
| Booleans | do not use the `is` prefix | prefer a meaningful name |
| All names | meaningful | not `x`, `tmp` |

```kotlin
// ❌
class userRepository
val item_count = 0
val isActive: Boolean = true
val d = 5

// ✅
class UserRepository
val itemCount = 0
val active: Boolean = true
val retryDelaySeconds = 5
```

---

## §2.2 Recommended Folder Structure

```
project/
├── data/          // Repositories, data sources
├── domain/        // Business logic
├── presentation/  // UI/ViewModels
├── utils/         // Helpers
├── di/            // Dependency Injection
└── core/          // Common modules
```

| Put here | Folder |
|---|---|
| Repositories, data sources | `data/` |
| Business logic | `domain/` |
| UI and ViewModels | `presentation/` |
| Helpers | `utils/` |
| Dependency injection setup | `di/` |
| Common modules | `core/` |

---

## §2.3 Folder Structure Guidelines

- Follow Clean Architecture.
- Separate domain, data and presentation.
- Avoid tight coupling.

```kotlin
// ❌ presentation reaching straight into a data source
class ProfileViewModel(private val api: RetrofitUserApi)

// ✅ presentation depends on a domain abstraction
class ProfileViewModel(private val getUser: GetUserUseCase)
```

---

### Naming & Structure Checklist (per PR)

| Check | Status |
|---|---|
| Classes PascalCase (§2.1) | ☐ |
| Variables camelCase (§2.1) | ☐ |
| Booleans avoid `is` prefix (§2.1) | ☐ |
| Names are meaningful (§2.1) | ☐ |
| Files placed in data / domain / presentation / utils / di / core per role (§2.2) | ☐ |
| Clean Architecture followed (§2.3) | ☐ |
| Domain, data and presentation separated (§2.3) | ☐ |
| No tight coupling across layers (§2.3) | ☐ |
