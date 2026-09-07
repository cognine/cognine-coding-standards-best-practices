---
name: vuejs-testing-standards
description: >
  Apply this skill when working on Vue.js projects that need guidance on
  testing strategy. Use this when a user asks what to unit/component/
  integration/API/E2E test in a Vue project, or what test types are
  mandatory vs. recommended. Also trigger when reviewing test coverage for
  a Vue codebase.
---

# Vue.js Testing Standards

Covers: testing requirements by type — mapped to §10 (Testing Standards) of
the Coding Standards & Best Practices (Vue.js) document.

---

## §10.1 Test Types

| Test Type | Requirement |
|---|---|
| Unit Testing | Mandatory |
| Integration Testing | Recommended |
| API Testing | Recommended |
| End-to-End Testing | Recommended |
| Component Testing | Mandatory |

```js
// ✅ Component test (Vitest + Vue Test Utils)
import { mount } from '@vue/test-utils';
import UserProfile from '@/components/UserProfile.vue';

test('renders the user name', () => {
  const wrapper = mount(UserProfile, { props: { user: { name: 'Ada' } } });
  expect(wrapper.text()).toContain('Ada');
});
```

```js
// ✅ Unit test for a composable
import { useFetchData } from '@/composables/useFetchData';

test('useFetchData exposes loading state', () => {
  const { loading } = useFetchData('/api/x');
  expect(loading.value).toBe(true);
});
```

---

### Testing Checklist (per PR)

| Check | Status |
|---|---|
| New composables/services/utilities have unit tests | ☐ |
| New/changed components have component tests (rendering, props, emitted events) | ☐ |
| API service integrations have tests (mocked backend) where practical | ☐ |
| Critical user flows have E2E coverage where applicable | ☐ |
| Coverage stays at or above the project's minimum threshold | ☐ |
