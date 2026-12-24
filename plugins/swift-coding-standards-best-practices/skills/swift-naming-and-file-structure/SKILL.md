---
name: swift-naming-and-file-structure
description: >
  Apply this skill when naming or placing SwiftUI code: how to name a View,
  ViewModel, variable or Bool; which folder a View/ViewModel/Model/Service/
  Component/Extension/Utility/Asset belongs in; or how to structure a new
  SwiftUI project. Also trigger when reviewing for naming or file-placement
  violations, or UI logic leaking into the wrong layer.
---

# SwiftUI Naming Conventions & Folder Structure

Covers: naming rules, recommended folder structure and folder guidelines —
mapped to §2.1, §2.2 and §2.3 of the SwiftUI Coding Standards document.

---

## §2.1 Naming Conventions

| Element | Convention | Example |
|---|---|---|
| Views | PascalCase | `UserProfileView` |
| Variables | camelCase | `isLoading` |
| ViewModels | PascalCase with `ViewModel` suffix | `UserViewModel` |
| Any name | Meaningful, descriptive | — |

```swift
// ❌
class User: ObservableObject {}
struct upv: View { var Loading = false }

// ✅
final class UserViewModel: ObservableObject {}
struct UserProfileView: View { var isLoading = false }
```

---

## §2.2 Folder Structure

```
Project/
├── Views/        // screens
├── ViewModels/   // presentation logic
├── Models/       // data models
├── Services/     // API / business services
├── Components/   // reusable UI pieces
├── Extensions/
├── Utilities/
└── Assets/
```

## §2.3 Folder Structure Guidelines

- Separate UI and logic.
- Follow MVVM.
- Keep reusable components isolated (in `Components/`).

```swift
// ❌ Views/UserView.swift contains API parsing and business rules
// ✅ Views/UserView.swift renders; ViewModels/UserViewModel.swift owns logic;
//    Services/UserService.swift performs the API call
```

---

### Naming & Structure Checklist (per PR)

| Check | Status |
|---|---|
| Views are PascalCase (§2.1) | ☐ |
| Variables are camelCase, names meaningful (§2.1) | ☐ |
| ViewModels end in `ViewModel` (§2.1) | ☐ |
| Files live in the matching folder (§2.2) | ☐ |
| UI separated from logic, MVVM followed (§2.3) | ☐ |
| Reusable components isolated (§2.3) | ☐ |
