---
name: expressjs-engineering-principles
description: >
  Apply this skill when working on Express.js/Node.js backend projects that
  need guidance on core engineering principles, mandatory coding standards,
  or recommended practices — readability, maintainability, exception
  handling, naming consistency, duplicated code, separation of concerns, or
  composition over inheritance. Use this when a user asks how a piece of
  backend code should be structured or styled at a fundamental level, or
  when reviewing Express.js code for baseline engineering quality.
---

# Express.js Core Engineering Principles

Covers: the six core principles the standards framework is built on, the
mandatory standards every project must follow, and the additionally recommended
practices — mapped to §1.3 (Core Engineering Principles), §1.4 (Mandatory Coding
Standards), and §1.5 (Recommended Practices) of the Coding Standards & Best
Practices (Express Js) document.

---

## §1.3 Core Engineering Principles

This framework exists to ensure consistency, readability, maintainability, and
security across all Express.js projects (§1.1 Purpose). Every decision on a piece
of backend code should be weighed against these six principles:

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

```js
// ❌ Hardcoded configuration + no exception handling
const client = new DbClient('postgres://prod-db:5432');
const user = await client.query(`SELECT * FROM users WHERE id = ${id}`);

// ✅ Config from environment, error handled, parameterized query
const client = new DbClient(process.env.DATABASE_URL);
try {
  const user = await client.query('SELECT * FROM users WHERE id = $1', [id]);
} catch (err) {
  logger.error('user lookup failed', { err, id });
  throw new AppError('USER_LOOKUP_FAILED', 500);
}
```

## §1.5 Recommended Practices

These aren't mandatory, but should be the default choice absent a specific reason
otherwise:

- Prefer composition over inheritance.
- Write self-documenting code.
- Maintain small and focused methods.
- Keep modules loosely coupled and highly cohesive.

```js
// ❌ Deep inheritance chain for shared behavior
class BaseRepository { /* ... */ }
class CachedRepository extends BaseRepository { /* ... */ }
class UserRepository extends CachedRepository { /* ... */ }

// ✅ Composition — inject the caching behavior instead
function createUserRepository({ db, cache }) {
  return {
    findById: (id) => cache.wrap(`user:${id}`, () => db.users.findById(id)),
  };
}
```

---

### Core Engineering Checklist (per PR)

| Check | Status |
|---|---|
| Code follows language-specific conventions consistently | ☐ |
| No hardcoded configuration values | ☐ |
| Exceptions are caught and handled, not swallowed or left to crash the process | ☐ |
| Naming is consistent across the change | ☐ |
| No duplicated logic that should be a shared function/module | ☐ |
| Business logic, data access, and presentation stay separated | ☐ |
| Sensitive data is handled securely (not logged, not hardcoded) | ☐ |
| Composition preferred over deep inheritance chains | ☐ |
| Methods stay small and focused on one responsibility | ☐ |
| Modules are loosely coupled and highly cohesive | ☐ |
