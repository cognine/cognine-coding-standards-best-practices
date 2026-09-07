---
name: angular-naming-and-file-structure
description: >
  Apply this skill when working on Angular projects that need guidance on
  naming conventions (classes, methods, variables, constants, folders,
  files, selectors) or project folder/file structure. Use this when a user
  asks how to name a class/method/variable/constant/component/service/
  directive/pipe/guard/interceptor, what suffix a file of a given type
  should use, where a feature/service/model file should live, or how to
  structure a new Angular project. Also trigger when reviewing code for
  naming-convention violations, layer separation issues (API calls in
  components), or file placement that doesn't match its role.
---

# Angular Naming Conventions & Folder/File Structure

Covers: class/method/variable/constant/folder/file/selector naming rules, the
recommended project structure, folder-structure guidelines (layering), and file
naming by type — mapped to §2 (Naming Conventions, Folder and File Structure)
and §3 (File Naming Conventions) of the Coding Standards & Best Practices
(Angular) document.

---

## §2.1 Naming Conventions

| Element | Convention | Example |
|---|---|---|
| Classes & Interfaces | PascalCase | `UserService`, `PaymentComponent` |
| Methods & Variables | camelCase | `getUserById()`, `totalAmount` |
| Constants | UPPER_SNAKE_CASE | `MAX_RETRY_COUNT`, `DEFAULT_TIMEOUT` |
| Folders (Modules/Features) | lowercase, kebab-case | `user-management`, `shared-components` |
| Files | kebab-case + suffix | `user.service.ts`, `login.component.ts` |
| Enums | PascalCase (values UPPER_CASE) | `OrderStatus.PENDING` |
| Generic Type Parameters | Single uppercase letter | `T`, `K`, `V` |
| Directives | camelCase selector | `appHighlight` |
| Test Files | Suffix with `.spec.ts` | `user.service.spec.ts` |
| Components | kebab-case selector | `app-user-list` |
| Pipes | camelCase | `currencyFormat` |

```ts
// ❌ Inconsistent naming
class userService { }
const max_retry_count = 3;
function GetUserById() { }

// ✅ Following §2.1
class UserService { }
const MAX_RETRY_COUNT = 3;
function getUserById() { }
```

## §2.2 Project Structure with Inline Comments

```
src/app/
├── core/              // Singleton services, interceptors, guards, global configs
├── shared/            // Reusable components, directives, pipes (no business logic)
├── features/          // Feature modules (lazy-loaded where possible)
│   ├── user/          // User feature (components, services, models)
│   ├── dashboard/     // Dashboard feature
├── services/          // API services (HTTP calls, business logic)
├── models/            // Interfaces, types, enums (application data structures)
├── state/             // State management (NgRx / Signals store)
├── interceptors/      // HTTP interceptors (auth, logging, error handling)
├── guards/            // Route guards (auth, role-based access)
├── config/            // Environment configs, app-level constants
├── utils/             // Stateless utility/helper functions
└── app.routes.ts      // Application routing configuration
```

## §2.3 Folder Structure Guidelines

- Avoid circular dependencies.
- Ensure modules have single responsibility.
- Keep business logic separate from infrastructure.
- UI logic should stay in components.
- Business logic should be placed in services or composables.
- API communication should be centralized in service modules.
- Use repository/service pattern for backend calls.
- Avoid direct API calls inside Angular components.
- Maintain separation between UI, state management, and business logic.

```ts
// ❌ Component calling HttpClient directly
@Component({ selector: 'app-user-list' })
export class UserListComponent {
  private http = inject(HttpClient);
  loadUsers() {
    this.http.get('/api/users').subscribe(users => (this.users = users));
  }
}

// ✅ Component delegates to a service
@Component({ selector: 'app-user-list' })
export class UserListComponent {
  private userService = inject(UserService);
  loadUsers() {
    this.userService.getUsers().subscribe(users => (this.users = users));
  }
}
```

## §3.1 General File Naming Rules

- Use kebab-case for all Angular file names (e.g., `user-profile.component.ts`,
  `app-header.component.ts`).
- Use meaningful and descriptive file names that clearly represent their
  purpose.
- Keep naming consistent across the entire codebase.
- Use Angular standard suffixes (`.component.ts`, `.service.ts`, etc.).

## §3.2 File Naming by Type

| Type | Convention | Example |
|---|---|---|
| Components | kebab-case + `.component.ts` | `login-form.component.ts` |
| Base/Reusable Components | prefix `base-`/`app-` | `base-button.component.ts`, `app-input.component.ts` |
| Page/Feature Components | kebab-case + `.component.ts` | `home-page.component.ts` |
| Services | kebab-case + `.service.ts` | `auth.service.ts` |
| State Management (NgRx/Signals) | kebab-case + `.store.ts` | `user.store.ts`, `cart.store.ts` |
| Models/Interfaces | kebab-case + `.model.ts`/`.interface.ts` | `user.model.ts`, `order.interface.ts` |
| Utility Files | kebab-case | `format-date.util.ts` |
| Constants/Config | kebab-case | `api.constants.ts`, `app.config.ts` |
| Routing Configuration | kebab-case + `.routes.ts` | `app.routes.ts`, `feature.routes.ts` |
| Directives | kebab-case + `.directive.ts` | `highlight.directive.ts` |
| Pipes | kebab-case + `.pipe.ts` | `currency-format.pipe.ts` |
| Guards | kebab-case + `.guard.ts` | `auth.guard.ts` |
| Interceptors | kebab-case + `.interceptor.ts` | `auth.interceptor.ts` |
| Test Files | match source + `.spec.ts` | `user.service.spec.ts` |

---

### Naming & Structure Checklist (per PR)

| Check | Status |
|---|---|
| Classes/interfaces use PascalCase; methods/variables use camelCase | ☐ |
| Constants use UPPER_SNAKE_CASE | ☐ |
| Folders/files use kebab-case; components have a kebab-case selector | ☐ |
| Each file's suffix matches its type (`.component.ts`, `.service.ts`, etc.) | ☐ |
| Base/reusable components are prefixed `base-`/`app-` | ☐ |
| New files land in the recommended directory for their role | ☐ |
| No component calls `HttpClient` directly — delegated to a service | ☐ |
| Business logic stays in services/composables, not components | ☐ |
| Test files use `.spec.ts` and mirror the source file name | ☐ |
| No circular dependencies | ☐ |
