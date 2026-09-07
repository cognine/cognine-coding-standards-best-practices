---
name: vuejs-commenting-documentation
description: >
  Apply this skill when working on Vue.js projects that need guidance on
  code commenting or project documentation. Use this when a user asks how
  to comment a component/composable/service, how to document props/
  emitted events, how to write JSDoc for a composable, or what to document
  at the project level. Also trigger when reviewing code for missing
  component descriptions, undocumented props/events, missing JSDoc on
  composables, or a project missing required documentation artifacts.
---

# Vue.js Commenting & Documentation Standards

Covers: inline commenting rules, component/function documentation, and
required project-level documentation — mapped to §4 (Commenting and
Documentation Standards) of the Coding Standards & Best Practices (Vue.js)
document.

---

## §4.1 Inline Commenting Standards

- Write comments only when the intent of the code is not obvious; avoid
  comments that simply repeat what the code does.
- Use comments to explain *why* a particular approach or logic was chosen.
- Complex business logic in composables or services must include comments
  explaining the reasoning.
- State management actions and mutations must include comments describing
  the state change purpose.
- Remove outdated comments, commented-out code, and debugging comments
  before merging to production.
- Keep comments and documentation up to date whenever related code is
  modified.

```js
// ❌ Comment repeats the code
// set loading true
loading.value = true;

// ✅ Comment explains why
// Show the skeleton loader immediately so users see progress feedback
// during the (potentially slow) initial fetch
loading.value = true;
```

## §4.2 Component and Function Documentation

- All reusable components must include a brief description of their
  purpose via a comment block at the top of the `<script>` section.
- All props must be documented with type, required status, and default
  values.
- All emitted events must be documented with expected payload.
- Composable functions must include JSDoc comments with `@param` and
  `@returns`.
- Service modules must document the API endpoints they interact with.
- Utility functions must include usage examples for complex logic.

```vue
<script setup>
/**
 * Displays a paginated list of orders for the current user.
 */
const props = defineProps({
  /** The user id whose orders are displayed. Required. */
  userId: { type: String, required: true },
});

/** Emitted when an order row is selected; payload is the selected order id. */
const emit = defineEmits(['order-selected']);
</script>
```

```js
/**
 * Fetches a page of orders for a given user.
 * @param {string} userId - the user to fetch orders for
 * @param {number} page - zero-based page index
 * @returns {Promise<Order[]>} the requested order page
 */
export async function getOrders(userId, page) {
  // GET /api/users/:userId/orders?page=:page
  return http.get(`/api/users/${userId}/orders`, { params: { page } });
}
```

## §4.3 Project-Level Documentation

All projects must contain documentation including:

- Requirements Documents
- Style Guides
- Architecture diagram
- Deployment Strategy
- Readme Files
- Project Source Repositories
- State management flow

---

### Commenting & Documentation Checklist (per PR)

| Check | Status |
|---|---|
| Comments explain *why*, not just restate the code | ☐ |
| Complex business logic/state changes have explanatory comments | ☐ |
| No outdated comments, commented-out code, or debug logs left in | ☐ |
| Reusable components have a top-of-`<script>` purpose description | ☐ |
| Every prop is documented with type, required status, default | ☐ |
| Every emitted event documents its payload | ☐ |
| Composable functions have JSDoc (`@param`, `@returns`) | ☐ |
| Service modules document the endpoints they call | ☐ |
| Non-trivial utility functions include a usage example | ☐ |
| README, architecture diagram, and state-management flow docs are current | ☐ |
