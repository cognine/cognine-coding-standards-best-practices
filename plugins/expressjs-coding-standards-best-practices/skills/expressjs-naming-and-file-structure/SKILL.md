---
name: expressjs-naming-and-file-structure
description: >
  Apply this skill when working on Express.js/Node.js backend projects
  that need guidance on naming conventions (variables, functions, classes,
  constants, files, folders) or project folder/file structure. Use this
  when a user asks how to name a variable/function/class/constant/file,
  where a route/controller/service/repository/middleware/validator file
  should live, what suffix a file of a given type should use, or how to
  structure a new Express project. Also trigger when reviewing code for
  naming-convention violations, layer separation issues, or file placement
  that doesn't match its role.
---

# Express.js Naming Conventions & Folder/File Structure

Covers: variable/function/class/constant/file naming rules, the recommended
folder structure, folder-structure guidelines (layering), and file naming by
type — mapped to §2 (Naming Conventions, Folder and File Structure) and §3 (File
Naming Conventions) of the Coding Standards & Best Practices (Express Js)
document.

---

## §2.1 Naming Conventions

- Use **camelCase** for variables, functions, and method names
  (e.g., `getUserById`, `isAuthenticated`).
- Use **PascalCase** for class names (e.g., `UserService`, `AppError`).
- Use **UPPER_CASE** for constants and environment variable references
  (e.g., `MAX_RETRIES`, `DB_HOST`).
- Use **kebab-case** for file and folder names
  (e.g., `user-profile.service.js`, `auth-token.middleware.js`).
- Use single quotes for strings (enforced via ESLint).
- Always use semicolons (enforced via ESLint).

```js
// ❌ Inconsistent naming
const user_id = req.params.id;
class userService { }
const maxRetries = 3;

// ✅ Following §2.1
const userId = req.params.id;
class UserService { }
const MAX_RETRIES = 3;
```

## §2.2 Folder Structure with Inline Comments

```
src/
├── routes/                // Route definitions (*.routes.js)
├── controllers/           // Request/response orchestration (*.controller.js)
├── services/              // Business logic (*.service.js)
├── repositories/          // Data access layer (*.repository.js)
├── middleware/            // Auth, rate-limit, error handler middleware
├── validators/            // Joi/Zod validation schemas (*.validator.js)
├── errors/                // Custom error classes (app-error.js)
├── config/                // Centralized configuration & env loaders
├── utils/                 // Domain-scoped utilities (date-formatter.js)
├── app.js / server.js     // Entry point
tests/
├── unit/                  // Unit tests (*.test.js)
└── integration/           // Integration tests (*.api.test.js)
```

## §2.3 Folder Structure Guidelines

- Avoid circular dependencies; detect and prevent with `npx madge --circular src/`.
- Ensure modules have single responsibility.
- Keep business logic separate from infrastructure.
- Route files must be separated from business logic — no direct DB queries in
  route handlers.
- Controllers must only handle request/response orchestration and must not
  contain database access code.
- Service layer must not reference Express objects (`req`, `res`, `next`) — this
  keeps it framework-agnostic.
- Middleware must be stored in a dedicated `middleware/` folder and reused across
  routes.
- Validation schemas must be stored in `validators/`; avoid inline validation
  inside routes.
- Error handling components must be centralized (custom error classes + global
  error middleware).
- Environment-specific values must be referenced via `config/`/env loaders,
  never hardcoded in source files.
- Build output folders (`dist/`, `build/`, `coverage/`) must not be committed.
- The dependency lock file (`package-lock.json`/`yarn.lock`/`pnpm-lock.yaml`)
  must be committed.
- A clear entry point must exist (`app.js` for middleware/routes, `server.js`
  for `app.listen`).

```js
// ❌ Controller doing data access directly
export async function getOrder(req, res) {
  const order = await db.query('SELECT * FROM orders WHERE id = $1', [req.params.id]);
  res.json(order);
}

// ✅ Controller orchestrates; repository does data access
export async function getOrder(req, res, next) {
  try {
    const order = await orderService.getById(req.params.id);
    res.json(order);
  } catch (err) {
    next(err);
  }
}
```

## §3.1 General File Naming Rules

- Use kebab-case for all file and folder names.
- Use meaningful, descriptive file names that clearly represent their purpose.
- Keep naming consistent across the entire codebase.

## §3.2 File Naming by Type

| Type | Convention | Example |
|---|---|---|
| Route files | `*.routes.js` | `user.routes.js`, `auth.routes.js` |
| Controllers | `*.controller.js` | `user.controller.js` |
| Services | `*.service.js` | `user-profile.service.js` |
| Repositories | `*.repository.js` | `user.repository.js` |
| Middleware | `*.middleware.js` | `auth-token.middleware.js` |
| Validators | `*.validator.js` | `user.validator.js` |
| Error classes | descriptive kebab-case | `app-error.js` |
| Configuration | descriptive kebab-case | `db-config.js`, `env-loader.js` |
| Utilities | descriptive kebab-case | `date-formatter.js` |
| Unit test files | `*.test.js` or `*.spec.js` | `user.service.test.js` |
| Integration test files | `*.api.test.js` | `user.api.test.js` |

---

### Naming & Structure Checklist (per PR)

| Check | Status |
|---|---|
| Variables/functions/methods use camelCase | ☐ |
| Classes use PascalCase | ☐ |
| Constants/env-var references use UPPER_CASE | ☐ |
| Files and folders use kebab-case | ☐ |
| Strings use single quotes; statements end with semicolons | ☐ |
| New files land in the recommended directory for their role | ☐ |
| Each file's suffix matches its type (`.routes.js`, `.controller.js`, etc.) | ☐ |
| Routes contain no direct DB queries | ☐ |
| Controllers only orchestrate request/response, no DB access | ☐ |
| Services don't reference `req`/`res`/`next` | ☐ |
| Middleware lives in `middleware/`; validators live in `validators/` | ☐ |
| Error handling is centralized | ☐ |
| No hardcoded environment-specific values outside `config/` | ☐ |
| `dist/`/`build/`/`coverage/` are git-ignored, not committed | ☐ |
| Lock file is committed | ☐ |
| A single, clear entry point exists | ☐ |
| No circular dependencies (`npx madge --circular src/`) | ☐ |
