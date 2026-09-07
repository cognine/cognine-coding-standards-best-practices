---
name: vuejs-architecture-security-performance
description: >
  Apply this skill when working on Vue.js projects that need guidance on
  architecture and design principles (SOLID, dependency injection,
  separation of concerns), secure coding (credentials, localStorage,
  v-html/sanitization, RBAC), or performance (lazy loading, code splitting,
  watchers vs. computed, virtualization). Use this when a user asks how to
  structure a feature architecturally, how to secure a credential/token/
  HTML-injection point, or how to make a component/list render faster.
  Also trigger when reviewing code for layering violations, security
  issues, or performance anti-patterns.
---

# Vue.js Architecture, Security & Performance

Covers: the Architecture & Design Principles Matrix, Secure Coding
Expectations, and Performance Guidelines — mapped to §5.1, §5.2, and §5.3 of
the Coding Standards & Best Practices (Vue.js) document.

---

## §5.1 Architecture & Design Principles Matrix

| Principle | Description | Mandatory / Recommended |
|---|---|---|
| SOLID Principles | Ensure maintainable and extensible code | Mandatory |
| Dependency Injection | Follow loose coupling between components | Mandatory |
| Separation of Concerns | Separate business logic, data access, and presentation layers | Mandatory |
| Domain-Driven Design | Model code based on business domain concepts | Recommended |
| Clean Architecture | Maintain independence of business logic from framework | Recommended |
| Modular Architecture | Break the application into logical modules or services | Mandatory |

## §5.2 Secure Coding Expectations

**Hard-coded Credentials:**
- Avoid hardcoded credentials in the project.
- Store credentials outside the codebase in secure environments.
- Use secure environment configuration (`.env`, build-time variables).
- Never commit passwords or API keys to version control.
- Protect against OWASP Top 10 vulnerabilities.
- Avoid deprecated functions — they carry security, performance, and
  compatibility risk.

**Vue Specific Security Practices:**
- Never expose API keys in frontend code.
- Use environment variables (`.env`).
- Ensure APIs use HTTPS.
- Sanitize and validate user input.
- Avoid storing sensitive information in `localStorage`.
- Implement role-based access control.
- Regularly audit dependencies using `npm audit`.

```vue
<!-- ❌ Raw v-html, token in localStorage -->
<div v-html="userSuppliedHtml"></div>
<script setup>
localStorage.setItem('authToken', token);
</script>

<!-- ✅ Sanitized HTML; token kept out of localStorage -->
<div v-html="sanitizedHtml"></div>
<script setup>
import DOMPurify from 'dompurify';
const sanitizedHtml = computed(() => DOMPurify.sanitize(userSuppliedHtml.value));
// prefer an httpOnly cookie or in-memory store for the token instead
</script>
```

## §5.3 Performance Guidelines

- Implement lazy loading for routes.
- Use code splitting to reduce bundle size.
- Avoid unnecessary watchers.
- Use computed properties for derived state.
- Optimize large lists using virtualization.
- Use dynamic imports for heavy components.

```js
// ❌ Eagerly imported route component
import DashboardView from '@/views/DashboardView.vue';
const routes = [{ path: '/dashboard', component: DashboardView }];

// ✅ Lazy-loaded route
const routes = [{ path: '/dashboard', component: () => import('@/views/DashboardView.vue') }];
```

```js
// ❌ Watcher used purely to derive a value
const fullName = ref('');
watch([firstName, lastName], () => { fullName.value = `${firstName.value} ${lastName.value}`; });

// ✅ computed() for a pure derivation
const fullName = computed(() => `${firstName.value} ${lastName.value}`);
```

---

### Architecture, Security & Performance Checklist (per PR)

| Check | Status |
|---|---|
| Mandatory matrix principles (SOLID, DI, SoC, Modular Architecture) are followed | ☐ |
| No hardcoded credentials; secrets live in `.env`/build-time config | ☐ |
| No API key exposed in shipped frontend code | ☐ |
| All API calls use HTTPS | ☐ |
| User input is sanitized/validated before use | ☐ |
| No sensitive data stored in `localStorage` | ☐ |
| `v-html` usage is sanitized (DOMPurify or equivalent) | ☐ |
| Role-based access control is enforced where applicable | ☐ |
| Dependencies audited with `npm audit` | ☐ |
| Routes are lazy-loaded; heavy components use dynamic `import()` | ☐ |
| `watch`/`watchEffect` used only for real side effects, not derivations — `computed()` used instead | ☐ |
| Large lists use virtualization | ☐ |
