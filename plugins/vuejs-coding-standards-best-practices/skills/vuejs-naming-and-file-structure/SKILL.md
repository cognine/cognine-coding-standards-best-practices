---
name: vuejs-naming-and-file-structure
description: >
  Apply this skill when working on Vue.js projects that need guidance on
  naming conventions (variables, functions, props, components, composables,
  events, constants) or project folder/file structure. Use this when a user
  asks how to name a variable/function/prop/component/composable/event/
  constant, what convention a component/composable/service/store/utility
  file should use, where a file belongs, or how to structure a new Vue
  project. Also trigger when reviewing code for naming-convention
  violations, layer separation issues (API calls in components), or file
  placement that doesn't match its role.
---

# Vue.js Naming Conventions & Folder/File Structure

Covers: variable/function/prop/component/composable/event/constant naming
rules, the recommended folder structure, folder-structure guidelines
(layering), and file naming by type — mapped to §2 (Naming Conventions,
Folder and File Structure) and §3 (File Naming Conventions) of the Coding
Standards & Best Practices (Vue.js) document.

---

## §2.1 Naming Conventions

- Use **camelCase** for variables, functions, props, and method names
  (e.g., `getUserData`, `isLoading`).
- Use **PascalCase** for component names and file names (e.g.,
  `UserProfile.vue`, `AppHeader.vue`).
- Use **UPPER_SNAKE_CASE** for constants (e.g., `MAX_RETRY_COUNT`,
  `API_BASE_URL`).
- Use **kebab-case** for custom event names (e.g., `@item-selected`,
  `@form-submitted`).
- Use **camelCase** for composable function names prefixed with `use`
  (e.g., `useAuth`, `useFetchData`).
- Prefix base/presentational components with `Base` or `App` (e.g.,
  `BaseButton.vue`, `AppIcon.vue`).
- Max line length: 100 characters.
- Indentation: 2 or 4 spaces.

```vue
<!-- ❌ camelCase event name, non-prefixed base component -->
<Button @itemSelected="onSelect" />

<!-- ✅ kebab-case event, Base-prefixed component -->
<BaseButton @item-selected="onSelect" />
```

```js
// ❌ Composable not prefixed with "use"
export function fetchData() { ... }

// ✅ Following §2.1
export function useFetchData() { ... }
```

## §2.2 Folder Structure with Inline Comments

```
src/
├── assets/                // Static assets: images, fonts, global styles
├── components/            // Reusable UI components (PascalCase .vue files)
├── views/                 // Page-level route components
├── router/                // Vue Router configuration and route definitions
├── store/                 // State management (Vuex/Pinia stores)
├── services/               // API communication and backend service modules
├── composables/            // Reusable composition functions (use*.js)
├── utils/                 // Utility/helper functions
├── plugins/                // Vue plugin registrations
├── constants/              // Application constants and enums
├── App.vue                // Root application component
└── main.js                // Application entry point
```

## §2.3 Folder Structure Guidelines

- Avoid circular dependencies.
- Ensure modules have single responsibility.
- Keep business logic separate from infrastructure.
- UI logic should stay in components.
- Business logic should be placed in services or composables.
- API communication should be centralized in service modules.
- Use repository/service pattern for backend calls.
- Avoid direct API calls inside Vue components.
- Maintain separation between UI, state management, and business logic.

```vue
<!-- ❌ Component calling axios directly -->
<script setup>
import axios from 'axios';
const users = ref([]);
axios.get('/api/users').then(res => (users.value = res.data));
</script>

<!-- ✅ Component delegates to a service -->
<script setup>
import { getUsers } from '@/services/userService';
const users = ref(await getUsers());
</script>
```

## §3.1 General File Naming Rules

- Use PascalCase for all Vue single-file component names (e.g.,
  `UserProfile.vue`, `AppHeader.vue`).
- Use meaningful and descriptive file names that clearly represent their
  purpose.
- Keep naming consistent across the entire codebase.

## §3.2 File Naming by Type

| Type | Convention | Example |
|---|---|---|
| Vue Components | PascalCase | `LoginForm.vue`, `UserProfile.vue` |
| Base/Presentational Components | Prefix `Base`/`App` | `BaseButton.vue`, `BaseInput.vue` |
| View/Page Components | PascalCase | `HomePage.vue`, `DashboardView.vue` |
| Composables | camelCase, prefixed `use` | `useAuth.js`, `useFetchData.js` |
| Services | camelCase | `authService.js`, `userService.js` |
| Store modules | camelCase | `userStore.js`, `cartStore.js` |
| Utility files | camelCase | `formatDate.js`, `validateInput.js` |
| Constants | camelCase | `apiConstants.js`, `appConfig.js` |
| Router configuration | `index.js` inside `router/` | `router/index.js` |
| Test files | source name + `.test`/`.spec` | `UserProfile.spec.js` |

---

### Naming & Structure Checklist (per PR)

| Check | Status |
|---|---|
| Variables/functions/props use camelCase; components/files use PascalCase | ☐ |
| Constants use UPPER_SNAKE_CASE; custom events use kebab-case | ☐ |
| Composables are camelCase, prefixed `use` | ☐ |
| Base/presentational components are prefixed `Base`/`App` | ☐ |
| Services/store modules/utils/constants use camelCase, not PascalCase | ☐ |
| New files land in the recommended directory for their role | ☐ |
| No component calls `axios`/`fetch` directly — delegated to a service | ☐ |
| Business logic stays in services/composables, not components | ☐ |
| Test files match the source name with `.test`/`.spec` suffix | ☐ |
| No circular dependencies | ☐ |
