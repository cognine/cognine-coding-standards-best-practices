---
name: expressjs-dependency-governance
description: >
  Apply this skill when working on Express.js/Node.js backend projects
  that need guidance on choosing, approving, or auditing npm dependencies.
  Use this when a user asks which library to use for a given purpose (web
  framework, validation, logging, auth, ORM, testing, etc.), whether a
  library is safe/approved, how to check for vulnerable or unmaintained
  dependencies, or whether a package should be replaced. Also trigger when
  reviewing a package.json diff or a new dependency being added.
---

# Express.js Dependency Governance

Covers: the approved library list, dependency management rules, and the list of
libraries to avoid — mapped to §6 (Commonly Used & Approved Libraries/
Dependencies) and §7 (List of Libraries to Avoid) of the Coding Standards & Best
Practices (Express Js) document.

---

## §6 Approved Libraries by Purpose

Only one library should be used per purpose — don't let a duplicate creep in
alongside an already-approved choice.

| Category | Library | Purpose |
|---|---|---|
| Web Framework | Express.js | HTTP server and routing |
| Validation | Zod | Schema-based input validation |
| Logging | Winston | Application logging |
| HTTP Client | Axios | Outbound HTTP requests |
| Authentication | jsonwebtoken | JWT creation and verification |
| Password Hashing | bcrypt | Secure password hashing |
| Security Headers | Helmet | HTTP header security |
| Rate Limiting | express-rate-limit | API abuse prevention |
| CORS | cors | Cross-origin resource sharing |
| API Documentation | Swagger / OpenAPI | API endpoint documentation |
| Testing | Jest | Unit and integration testing |
| ORM / Query Builder | Prisma / Knex | Database access and queries |
| File Upload | Multer | Multipart form/file handling |
| Date Handling | date-fns | Lightweight date utilities |
| Environment Config | dotenv | Environment variable loading |

## §6.1 Dependency Management Rules

- Libraries/dependencies must come from trusted repositories, be actively
  maintained, and have passed vulnerability scans.
- Only one library per purpose — no duplicate libraries serving the same
  function.
- Use `npm ci` (not `npm install`) for reproducible installs.
- All dependencies must be declared in `package.json`.
- Libraries must be checked for vulnerabilities with
  `npm audit --audit-level=high`.
- Unused libraries must be removed (use `npx depcheck`).
- Dependency updates follow: Dependabot PR → team review → staging deploy →
  merge.
- Acceptable licenses: MIT, Apache-2.0, BSD.
- No experimental/beta libraries in production without explicit approval.

## §7 Libraries to Avoid

| Category | Reason |
|---|---|
| Deprecated libraries | No longer maintained |
| Unverified GitHub packages | Security risk (poor docs, no updates in <1.5 yrs, many stale issues) |
| Libraries with restrictive licenses | Legal risk |
| Libraries with known vulnerabilities | Security risk |
| Unmaintained ORM frameworks | Compatibility issues |
| Legacy crypto libraries | Insecure encryption |

Specific call-outs:

- **`moment.js`** — deprecated, use `date-fns` instead (smaller bundle, actively
  maintained).
- **`request` / `request-promise`** — deprecated, use `Axios` instead.
- Libraries requiring `eval`-based execution — runtime security risk.
- Manually copied `node_modules` code — unmanaged, unversioned; always install
  via npm/yarn/pnpm instead.

```json
// ❌ package.json with a duplicate-purpose and a deprecated library
{
  "dependencies": {
    "moment": "^2.29.0",
    "date-fns": "^3.0.0",
    "request": "^2.88.0"
  }
}

// ✅ One library per purpose, none deprecated
{
  "dependencies": {
    "date-fns": "^3.0.0",
    "axios": "^1.6.0"
  }
}
```

---

### Dependency Governance Checklist (per PR that touches package.json)

| Check | Status |
|---|---|
| New dependency serves a purpose not already covered by an approved library | ☐ |
| Dependency comes from a trusted, actively maintained source | ☐ |
| `npm audit --audit-level=high` run with no new high/critical findings | ☐ |
| License is MIT, Apache-2.0, or BSD | ☐ |
| Not on the libraries-to-avoid list (deprecated, eval-based, unmaintained ORM, etc.) | ☐ |
| No experimental/beta library added without explicit approval | ☐ |
| Unused dependencies removed (`npx depcheck` clean) | ☐ |
| Lock file updated and committed | ☐ |
