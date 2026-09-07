---
name: vuejs-engineering-principles
description: >
  Apply this skill when working on Vue.js projects that need guidance on
  core engineering principles, mandatory coding standards, or recommended
  practices — readability, maintainability, exception handling, naming
  consistency, duplicated code, separation of concerns, or Composition API
  and composables. Use this when a user asks how a piece of Vue code should
  be structured or styled at a fundamental level, or when reviewing Vue
  code for baseline engineering quality.
---

# Vue.js Core Engineering Principles

Covers: the six core principles the standards framework is built on, the
mandatory standards every project must follow, and the recommended
practices — mapped to §1.3 (Core Engineering Principles), §1.4 (Mandatory
Coding Standards), and §1.5 (Recommended Practices) of the Coding Standards &
Best Practices (Vue.js) document.

---

## §1.3 Core Engineering Principles

| Principle | What it means |
|---|---|
| Readability | Code should be clear and understandable |
| Maintainability | Code should support long-term evolution |
| Consistency | Follow standard conventions |
| Security | Security coding practices must be followed |
| Testability | Code should support automated/unit testing |
| Modularity | Components must be loosely coupled |

## §1.4 Mandatory Coding Standards

The development team must adhere to every one of these, with no exceptions:

- Follow language-specific coding conventions.
- Avoid hardcoded configurations.
- Implement proper exception handling.
- Maintain consistent naming conventions.
- Avoid duplicated code.
- Maintain separation of concerns.
- Ensure secure handling of sensitive data.
- No direct API calls in components.
- Maintain structure.

```vue
<!-- ❌ Direct API call in a component, no error handling -->
<script setup>
const users = ref([]);
fetch('/api/users').then(r => r.json()).then(data => (users.value = data));
</script>

<!-- ✅ Delegated to a service; errors handled -->
<script setup>
import { getUsers } from '@/services/userService';

const users = ref([]);
const error = ref(null);

async function loadUsers() {
  try {
    users.value = await getUsers();
  } catch (e) {
    error.value = e;
  }
}
</script>
```

## §1.5 Recommended Practices

- Prefer composition over inheritance (use the Composition API and
  composables).
- Write self-documenting code.
- Maintain small and focused methods.
- Keep modules loosely coupled and highly cohesive.

```js
// ❌ Shared logic duplicated across components' Options API `data`/`methods`
export default {
  data() { return { user: null, loading: false }; },
  methods: {
    async fetchUser(id) { this.loading = true; this.user = await getUser(id); this.loading = false; },
  },
};

// ✅ Extracted into a composable, reused via composition
// composables/useUser.js
/**
 * Loads a user by id and tracks loading state.
 * @param {string} id - the user id
 * @returns {{ user: Ref, loading: Ref, load: Function }}
 */
export function useUser(id) {
  const user = ref(null);
  const loading = ref(false);
  async function load() {
    loading.value = true;
    user.value = await getUser(id);
    loading.value = false;
  }
  return { user, loading, load };
}
```

---

### Engineering Principles Checklist (per PR)

| Check | Status |
|---|---|
| Code follows Vue/JS conventions consistently | ☐ |
| No hardcoded configuration values | ☐ |
| Exceptions/errors are handled, not swallowed | ☐ |
| Naming is consistent across the change | ☐ |
| No duplicated logic that should be a shared composable/function | ☐ |
| Business logic, data access, and presentation stay separated | ☐ |
| Sensitive data is handled securely (not logged, not hardcoded) | ☐ |
| No direct API calls inside components | ☐ |
| Composition API/composables preferred over Options API duplication | ☐ |
| Methods stay small and focused; modules stay loosely coupled and cohesive | ☐ |
