---
name: nextjs-commenting-documentation
description: >
  Apply this skill when a Next.js task involves writing or reviewing comments,
  JSDoc, module README files, or required project documentation. Use it when asked
  when to comment, how to document a service or utility with JSDoc (@param,
  @returns), what documentation a project must contain, or when reviewing code for
  redundant comments, commented-out code, or stale docs.
---

# Next.js Commenting & Documentation

Covers: inline comments, function/module documentation, project-level
documentation — mapped to §4 (4.1–4.3) of the Next.js Open Source Coding
Standards document.

---

## §4.1 Inline commenting

- Comment only when intent is not obvious; never restate what the code does.
- Use comments to explain **why** an approach or logic was chosen.
- Remove outdated comments, commented-out code and debugging comments before merging to production.
- Keep comment format consistent; place comments directly above the code block they describe.
- Update comments and docs whenever the related code changes.

```ts
// ❌
// increment i
i++
// const old = getUser(id)

// ✅
// Retry once: the auth provider occasionally returns 401 right after token refresh
```

## §4.2 Function and module documentation

- Use JSDoc on functions, services and public utilities, with `@param` and `@returns`.
- Document possible exceptions/errors where applicable; give usage examples for complex utilities.
- Document business rules, domain logic, workarounds, edge cases and technical limitations.
- Keep a README or module-level doc for complex features/modules.

```ts
/**
 * Calculates the order total including tax.
 * @param items - Line items in the cart
 * @param taxRate - Decimal tax rate (e.g. 0.18)
 * @returns Total amount
 * @throws {ValidationError} If items is empty
 */
export const calculateTotal = (items: CartItem[], taxRate: number): number => { /* ... */ }
```

## §4.3 Project-level documentation

Every project must contain: requirements documents, style guides, an architecture
diagram, API documentation, database schema / ERD diagrams, a deployment
strategy, README files, and the project source repositories.

---

### Commenting & Documentation Checklist (per PR)

| Check | Status |
|---|---|
| Comments only where intent is non-obvious; none repeat code (§4.1) | ☐ |
| Comments explain *why* (§4.1) | ☐ |
| No commented-out code or debug comments (§4.1) | ☐ |
| Comments sit directly above the code and are consistent (§4.1) | ☐ |
| Comments/docs updated with code changes (§4.1) | ☐ |
| JSDoc with `@param`/`@returns` on functions, services, public utilities (§4.2) | ☐ |
| Errors, examples (complex utils), business rules and edge cases documented (§4.2) | ☐ |
| README/module doc for complex features (§4.2) | ☐ |
| Required project documents present (§4.3) | ☐ |
