---
name: nextjs-naming-and-file-structure
description: >
  Apply this skill when working on Next.js projects that need guidance on naming
  (components, hooks, services, repositories, constants, enums, types, API route
  paths, test files) or on folder/file structure. Use it when asked how to name a
  component/hook/service/file, where a service, repository, hook or feature module
  should live under src/, what the test file name should be, or how to lay out a
  new Next.js project. Also trigger when reviewing code for naming violations,
  circular dependencies, or misplaced files.
---

# Next.js Naming Conventions & Folder/File Structure

Covers: naming conventions, recommended folder structure, folder guidelines, and
file naming by type — mapped to §2 (2.1–2.3) and §3 (3.1–3.2) of the Next.js Open
Source Coding Standards document.

---

## §2.1 Naming conventions

| Element | Convention | Example |
|---|---|---|
| React components | PascalCase; file name matches component | `LoginForm.tsx` |
| Services, repositories, hooks, utilities (files) | camelCase | `userService.ts`, `useAuth.ts` |
| Custom hooks | prefix with `use` | `useAuth`, `useFetchUser` |
| Constants and enums | UPPER_SNAKE_CASE | `MAX_RETRY_COUNT` |
| TypeScript interfaces and types | PascalCase | `UserProfile`, `ApiResponse` |
| API route paths | kebab-case | `/api/user-profile` |

```ts
// ❌
export default function loginform() {}          // file: login_form.tsx
export function fetchUser() { useState(0) }     // hook without use prefix
const maxRetryCount = 3                          // constant
interface userProfile {}
// route: /api/userProfile

// ✅
export default function LoginForm() {}          // file: LoginForm.tsx
export function useFetchUser() { useState(0) }
const MAX_RETRY_COUNT = 3
interface UserProfile {}
// route: /api/user-profile
```

## §2.2 Folder structure

```
src/
├── app/            // App Router – pages, layouts, API routes
├── components/     // Reusable UI components
│   └── forms/      // Form-related components
├── modules/        // Feature-based code: auth, users, dashboard
│   └── [feature]/  // Own components, services, hooks, types
├── services/       // Business logic and API interaction
├── repositories/   // Data access operations
├── hooks/          // Reusable custom React hooks
├── utils/          // Utility helper functions
├── types/          // TypeScript interfaces and types
├── constants/      // Application constants and enums
├── lib/            // Third-party configs: axios, auth, SDKs
├── middleware/     // Next.js middleware logic
├── styles/         // Global styles
└── public/         // Static assets: images, icons
```

## §2.3 Folder structure guidelines

- Avoid circular dependencies.
- Every module has a single responsibility.
- Keep business logic separate from infrastructure.
- Each module holds its own components, services, hooks and types when needed.
- Group related files; do not dump unrelated files in one directory.
- Prefer feature-based over technology-based organization for modules.

## §3.1 General file naming rules

- Descriptive names that show purpose; no abbreviations unless widely recognized.
- Consistent naming across the codebase.
- Test files use `.test.ts` / `.test.tsx`.
- Tests sit next to the source file or inside a `__tests__` folder.

## §3.2 File naming by type

| Type | Convention | Example |
|---|---|---|
| React components | PascalCase, matches component | `LoginForm.tsx`, `UserProfile.tsx` |
| Services | camelCase | `userService.ts`, `authService.ts` |
| Repositories | camelCase | `userRepository.ts` |
| Custom hooks | camelCase with `use` | `useAuth.ts`, `useFetchUser.ts` |
| Utilities | camelCase | `formatDate.ts`, `validateInput.ts` |
| Constants | camelCase or UPPER_SNAKE_CASE file | `constants.ts`, `appConstants.ts` |
| Types/Interfaces | PascalCase or camelCase | `userTypes.ts`, `ApiResponse.ts` |
| API route paths | kebab-case | `/api/user-profile`, `/api/reset-password` |
| Test files | source name + `.test` | `userService.test.ts`, `LoginForm.test.tsx` |

---

### Naming & Structure Checklist (per PR)

| Check | Status |
|---|---|
| Component PascalCase, file name matches (§2.1, §3.2) | ☐ |
| Services/repos/hooks/utils files camelCase (§2.1, §3.2) | ☐ |
| Custom hooks prefixed `use` (§2.1) | ☐ |
| Constants/enums UPPER_SNAKE_CASE (§2.1) | ☐ |
| Interfaces/types PascalCase (§2.1) | ☐ |
| API route paths kebab-case (§2.1, §3.2) | ☐ |
| Files placed in the §2.2 folder for their role | ☐ |
| No circular dependencies; single-responsibility modules (§2.3) | ☐ |
| Business logic separated from infrastructure (§2.3) | ☐ |
| Feature modules own their components/services/hooks/types (§2.3) | ☐ |
| Test files named `.test.ts(x)` and co-located or in `__tests__` (§3.1, §3.2) | ☐ |
