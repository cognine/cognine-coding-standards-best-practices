---
name: expressjs-architecture-security
description: >
  Apply this skill when working on Express.js/Node.js backend projects
  that need guidance on architecture and design principles (SOLID,
  dependency injection, separation of concerns, Domain-Driven Design,
  Clean Architecture, modular architecture) or secure coding — credential
  handling, authentication/authorization, JWTs, input validation, SQL
  injection/XSS prevention, security headers, CSRF, file uploads, or safe
  error/log output. Use this when a user asks how to structure a feature
  architecturally or how to secure an endpoint/credential/response. Also
  trigger when reviewing code for layering violations, tight coupling, or
  security issues.
---

# Express.js Architecture & Secure Coding Expectations

Covers: the Architecture & Design Principles Matrix and Secure Coding
Expectations — mapped to §5 (Architecture & Design Principles), specifically
§5.1 and §5.2, of the Coding Standards & Best Practices (Express Js) document.

---

## §5.1 Architecture & Design Principles Matrix

All projects must align with these principles. They are subject to change based
on client-followed architecture — in that case, discuss with the Practice Head
and recommend the best-fit principles from this matrix.

| Principle | Description | Mandatory / Recommended |
|---|---|---|
| SOLID Principles | Ensure maintainable and extensible code | Mandatory |
| Dependency Injection | Follow loose coupling between components | Mandatory |
| Separation of Concerns | Separate business logic, data access, and presentation layers | Mandatory |
| Domain-Driven Design | Model code based on business domain concepts | Recommended |
| Clean Architecture | Maintain independence of business logic from framework | Recommended |
| Modular Architecture | Break the application into logical modules or services | Mandatory |

```js
// ❌ Tight coupling — concrete dependency instantiated inline
class OrderService {
  constructor() {
    this.db = new PostgresClient(process.env.DATABASE_URL);
  }
}

// ✅ Dependency injection — loosely coupled, easy to test
class OrderService {
  constructor({ orderRepository }) {
    this.orderRepository = orderRepository;
  }
}
```

## §5.2 Secure Coding Expectations

**Hard-coded Credentials:**
- Avoid hardcoded credentials in the project.
- Store credentials outside the codebase in secure environments.
- Use cloud-based secret management tools (KMS, Azure Key Vault, etc.) for
  managing and rotating credentials.
- Never commit passwords or API keys to version control.

**Authentication and Authorization:**
- Implement proper authentication (SSO, MFA, OpenID, etc.) and authorization
  (RBAC, appropriate IAM policies to limit access).
- Use signed, encrypted JSON Web Tokens (JWT) for stateless session management,
  with short expiration times.
- Use secure libraries for encryption and authentication.
- Validate all user inputs to prevent SQL injection and cross-site scripting
  (XSS).
- Protect against OWASP Top 10 vulnerabilities.
- Use a secure and approved list of libraries in the project.
- Avoid deprecated functions — they carry security, performance, and
  compatibility risk.
- Use `helmet()` middleware to set secure HTTP headers.
- Implement rate limiting on public API endpoints using `express-rate-limit`.
- Configure CORS to restrict allowed origins — never allow unrestricted access.
- Use parameterized queries or ORM protections (Prisma, Knex) to prevent SQL
  injection.
- Implement CSRF protection when using session-based authentication.
- Validate and restrict file uploads by type and size using `multer`.
- Error responses must not expose stack traces or internal system details.
- Logging must avoid storing sensitive information (passwords, tokens, PII).

```js
// ❌ Long-lived, unvalidated JWT; SQL built by concatenation
const token = jwt.sign(payload, secret); // no expiry
const rows = await db.query(`SELECT * FROM users WHERE email = '${email}'`);

// ✅ Short-lived JWT; parameterized query
const token = jwt.sign(payload, secret, { expiresIn: '15m' });
const rows = await db.query('SELECT * FROM users WHERE email = $1', [email]);
```

```js
// ❌ Error response leaks internals; log includes a token
res.status(500).json({ error: err.message, stack: err.stack });
logger.info('login attempt', { token: session.token });

// ✅ Sanitized response; sensitive value withheld from the log
logger.error('login failed', { err, userId });
res.status(500).json({ error: 'Something went wrong. Please try again.' });
logger.info('login attempt', { userId });
```

```js
// ✅ Entry point wiring the required security middleware
const app = express();
app.use(helmet());
app.use(cors({ origin: ['https://app.example.com'] }));
app.use(rateLimit({ windowMs: 15 * 60 * 1000, max: 100 }));
```

```js
// ✅ Restricted file upload
const upload = multer({
  limits: { fileSize: 5 * 1024 * 1024 },
  fileFilter: (req, file, cb) => {
    cb(null, ['image/png', 'image/jpeg'].includes(file.mimetype));
  },
});
```

---

### Architecture & Security Checklist (per PR)

| Check | Status |
|---|---|
| Mandatory matrix principles (SOLID, DI, SoC, Modular Architecture) are followed | ☐ |
| Recommended matrix principles considered where they fit (DDD, Clean Architecture) | ☐ |
| No hardcoded credentials anywhere in the change | ☐ |
| Authentication and authorization implemented and re-checked server-side | ☐ |
| JWTs are signed and carry a short `expiresIn` | ☐ |
| All user input is validated (schema-based) before use | ☐ |
| SQL/queries use parameterization or ORM methods, never string concatenation | ☐ |
| `helmet()`, `express-rate-limit`, and restrictive `cors()` are configured | ☐ |
| CSRF protection present for session-based auth flows | ☐ |
| File uploads restrict type and size via `multer` | ☐ |
| Error responses never include stack traces or internal details | ☐ |
| Logs never contain passwords, tokens, or PII | ☐ |
| No deprecated or known-insecure functions used | ☐ |
