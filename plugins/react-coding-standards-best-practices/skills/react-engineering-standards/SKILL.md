---
name: react-engineering-standards
description: >
  Apply this skill whenever working on React.js projects that require guidance on naming
  conventions, folder/file structure, commenting standards, documentation practices, or
  modern React 18 patterns. Use this whenever a user asks about how to name components,
  hooks, services, utilities, or files; how to organize a React project folder structure;
  what inline commenting or JSDoc standards to follow; what project-level documentation
  is required; or how to apply React 18 modern patterns such as Suspense, Error Boundaries,
  or concurrent features. Also trigger when reviewing or scaffolding React code for
  conformance with engineering standards.
---

# React Engineering Standards

Covers: Naming Conventions, Folder & File Structure, File Naming, Commenting &
Documentation Standards, and React 18 Modern Patterns.

---

## 2. Naming Conventions, Folder and File Structure

Consistent naming conventions and a well-organized folder structure are essential for
maintaining a scalable and readable React.js codebase.

### 2.1 Naming Conventions

| Convention | Rule | Example |
|---|---|---|
| Variables & Functions | camelCase | `getUserData` |
| Components | PascalCase | `UserProfile.tsx` |
| Constants | UPPER_SNAKE_CASE | `API_URL` |
| Custom Hooks | Prefix with `use` | `useAuth`, `useFetchData` |
| Names generally | Meaningful and descriptive | — |

- **Max line length:** 100 characters
- **Indentation:** 2 or 4 spaces (be consistent across the project)

### 2.2 Folder Structure with Inline Comments

Recommended folder structure for React.js projects:

```
src/
├── assets/            // Images, fonts, styles
├── components/        // Reusable UI components
├── features/          // Feature-based modules
├── pages/             // Route-level components
├── hooks/             // Custom hooks
├── services/          // API calls
├── store/             // Redux / state management
├── utils/             // Helper functions
├── constants/         // App constants
├── App.tsx            // Root component
└── main.tsx           // Entry point
```

### 2.3 Folder Structure Guidelines

- Use **feature-based structure** — group by domain, not by type
- **Avoid circular dependencies** between modules
- Keep **business logic separate** from infrastructure concerns
- **Separate UI and logic** — presentational components must not contain business rules
- **Centralize API calls** in the `services/` directory
- Use **hooks** (`hooks/`) for all reusable logic

---

## 3. File Naming Conventions

Consistent file naming is critical for project maintainability and developer onboarding.

### 3.1 General File Naming Rules

- Use **PascalCase** for component files
- Use **meaningful and descriptive** file names that clearly represent their purpose
- Keep naming **consistent across the entire codebase**

### 3.2 File Naming by Type

| File Type | Convention | Examples |
|---|---|---|
| React Components | PascalCase | `LoginForm.tsx`, `UserProfile.tsx` |
| Base/Presentational Components | Prefix `Base` or `App` | `BaseButton.tsx`, `AppInput.tsx` |
| View/Page Components | PascalCase | `HomePage.tsx`, `DashboardPage.tsx` |
| Custom Hooks | camelCase prefixed with `use` | `useAuth.ts`, `useFetchData.ts` |
| Services | camelCase | `authService.ts`, `userService.ts` |
| State Management (Redux/Store) | camelCase | `userSlice.ts`, `cartSlice.ts`, `store.ts` |
| Utility Files | camelCase | `formatDate.ts`, `validateInput.ts` |
| Constants | camelCase or UPPER_SNAKE_CASE | `apiConstants.ts`, `APP_CONFIG.ts` |
| Routing Configuration | `index.tsx` or `router.tsx` inside `routing/` or `routes/` | — |
| Test Files | Match source file with `.test` or `.spec` suffix | `UserProfile.test.tsx` |

---

## 4. Commenting and Documentation Standards

Clear and consistent commenting and documentation practices are essential for code
maintainability and knowledge transfer.

### 4.1 Inline Commenting Standards

- Write comments **only when intent is not obvious** — avoid comments that repeat what the code does
- Use comments to explain **why** a particular approach or logic was chosen, not what it does
- Complex business logic in services **must** include comments explaining the reasoning
- **Remove** outdated comments, commented-out code, and debugging comments before merging to production
- Keep comments and documentation **up to date** whenever related code is modified

### 4.2 Component and Function Documentation

- **Document all reusable components**
- All props must be documented with **type, required status, and default values**
- Hooks must include **JSDoc comments** with `@param` and `@returns`
- Service modules must document the **API endpoints** they interact with

Example JSDoc for a hook:
```ts
/**
 * Fetches user data from the API.
 * @param userId - The unique identifier of the user.
 * @returns An object containing user data, loading state, and error.
 */
export function useFetchUser(userId: string) { ... }
```

### 4.3 Project-Level Documentation

All projects must contain the following documentation artifacts:

| Document | Description |
|---|---|
| Requirements Documents | Functional and non-functional requirements |
| Style Guides | UI/UX and code style guidelines |
| Architecture Diagram | High-level system and component diagram |
| Deployment Strategy | Environment setup, CI/CD, and release process |
| README Files | Project overview, setup steps, and key commands |
| Project Source Repositories | Links and access instructions |
| State Management Flow | Diagram or description of state flows |

---

## 5.4 React 18 & Modern Patterns

Apply these patterns in all React 18+ projects:

| Pattern | Guidance |
|---|---|
| `Suspense` | Use for lazy loading UI — wrap lazy components with `<Suspense fallback={…}>` |
| `Error Boundaries` | Use for UI failure handling — wrap critical subtrees with a class-based Error Boundary or a library like `react-error-boundary` |
| Server State vs Client State | Separate clearly — server state belongs in RTK Query / TanStack Query, not Redux |
| Concurrent Features | Prefer concurrent features (`useTransition`, `useDeferredValue`) where applicable to keep UI responsive |

```tsx
// Example: Code splitting with Suspense
const Dashboard = React.lazy(() => import('./pages/DashboardPage'));

<Suspense fallback={<Spinner />}>
  <Dashboard />
</Suspense>
```
