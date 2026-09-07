---
name: expressjs-commenting-documentation
description: >
  Apply this skill when working on Express.js/Node.js backend projects
  that need guidance on code commenting or project documentation. Use
  this when a user asks how to comment a function/module/API route/config
  file, what to document at the project level, how to mark deprecated
  code, or how to reference a ticket in a TODO comment. Also trigger when
  reviewing code for missing JSDoc, unresolved/unticketed TODOs, or a
  project missing required documentation artifacts.
---

# Express.js Commenting & Documentation Standards

Covers: inline commenting rules, function/module JSDoc requirements, and
required project-level documentation — mapped to §4 (Commenting and
Documentation Standards) of the Coding Standards & Best Practices (Express Js)
document.

---

## §4.1 Inline Commenting Standards

- Comments must explain *why* the code exists, not just repeat what it does.
- Complex business logic must include comments explaining the reasoning behind
  the implementation.
- Security-related logic (auth, authorization, encryption) must include
  explanatory comments.
- Database queries with complex joins or conditions must include comments
  explaining the query purpose.
- Configuration files must include comments describing important variables and
  their usage.
- Unused or outdated comments must be removed to prevent misleading
  documentation.
- Sensitive information must never appear in comments or documentation.
- TODO/FIX comments must include a ticket reference (e.g., `TODO(JIRA-452)`) and
  must not remain unresolved in production.

```js
// ❌ Comment that repeats the code; unticketed TODO
// increments count by 1
function incrementCount(count) {
  return count + 1;
}
// TODO fix this later

// ✅ Comment explains why; ticketed TODO
// Order counts must round up so partial shipments still count as a unit sale
function incrementCount(count) {
  return count + 1;
}
// TODO(JIRA-452): replace with atomic DB counter once concurrent checkout lands
```

## §4.2 Function and Module Documentation

- All public functions, classes, and modules must contain a JSDoc comment
  explaining their purpose.
- Every API route must include documentation describing the endpoint purpose,
  request parameters, and response format.
- All controllers must include a short description of the operation they
  handle.
- All service methods must document the business rule or process implemented.
- Middleware functions must include comments explaining when and why they are
  triggered.
- Deprecated code must be marked with an `@deprecated` JSDoc tag indicating the
  replacement.
- Code comments must follow JSDoc style consistently across the project.

```js
/**
 * Marks an order as shipped and notifies the customer.
 * @param {string} orderId - the order to mark shipped
 * @returns {Promise<Order>} the updated order
 */
async function markShipped(orderId) { /* ... */ }

/**
 * @deprecated Use markShipped instead — this predates the notification step.
 */
async function markSent(orderId) { /* ... */ }
```

## §4.3 Project-Level Documentation

Every project must contain:

- Requirements documents
- Style guides
- Architecture diagram
- API documentation
- Database schema / ERD diagrams
- Deployment strategy
- README files

Project source repositories must also include:

- A `.env.example` file documenting all required environment variables.
- Swagger/OpenAPI documentation for all exposed API endpoints.
- An approved libraries list (`docs/approved-libraries.md`) with purpose,
  library name, and version.
- Error handling documentation describing custom error classes and patterns.

---

### Commenting & Documentation Checklist (per PR)

| Check | Status |
|---|---|
| Comments explain *why*, not just restate the code | ☐ |
| Complex business logic and security-sensitive code have explanatory comments | ☐ |
| Complex DB queries and config files are commented | ☐ |
| No sensitive information appears in comments | ☐ |
| TODO/FIX comments carry a ticket reference | ☐ |
| Every public function/class/module has a JSDoc comment | ☐ |
| Every API route documents purpose, params, and response format | ☐ |
| Deprecated code carries an `@deprecated` tag with the replacement | ☐ |
| `.env.example` documents every required environment variable | ☐ |
| Swagger/OpenAPI docs exist for all exposed endpoints | ☐ |
| Approved libraries list and error-handling docs are current | ☐ |
