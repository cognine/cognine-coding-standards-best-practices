---
name: nextjs-security
description: >
  Apply this skill whenever a Next.js task touches security: credentials and
  secrets, environment variables and NEXT_PUBLIC_, authentication/authorization
  (NextAuth, JWT, RBAC), input validation (Zod), XSS (DOMPurify), secure HTTP
  headers (CSP, X-Frame-Options, X-Content-Type-Options), HTTPS, rate limiting,
  localStorage use, encryption at rest, error exposure in API responses, and
  dependency vulnerability scanning. Also trigger when reviewing Next.js code for
  OWASP Top 10 issues or leaked secrets.
---

# Next.js Secure Coding Expectations

Covers: hard-coded credentials, authentication/authorization, and Next.js security
additions — mapped to §5.3 of the Next.js Open Source Coding Standards document
(and the env-exposure rule in §1.4).

---

## Hard-coded credentials

- No hardcoded credentials in the project; keep them outside the codebase in secure environments.
- Use cloud secret management (KMS, Azure Key Vault, etc.) to store and rotate credentials.
- Never commit passwords or API keys to version control (Git, Bitbucket, etc.).

```ts
// ❌
const stripeKey = 'sk_live_abc123456'
// ✅
const stripeKey = process.env.STRIPE_SECRET_KEY
```

## Authentication and authorization

- Proper authentication (SSO, MFA, OpenID) and authorization (RBAC, IAM policies limiting access).
- Signed, encrypted JWTs with short expiration for stateless sessions.
- Use secure libraries for encryption and authentication; avoid deprecated functions.
- Validate all user input (SQL injection, XSS); protect against OWASP Top 10.
- Use only the approved list of libraries.

## Next.js security additions

| Rule | Example / note |
|---|---|
| Sensitive config in env vars; `.env.local` for environment-specific values | `process.env.DATABASE_URL` |
| Only safe vars use `NEXT_PUBLIC_`; never DB creds, API keys or JWT secrets | ❌ `NEXT_PUBLIC_JWT_SECRET` |
| Validate all API request data with Zod before processing | `schema.parse(await req.json())` |
| Sanitize user input with DOMPurify; don't render raw user input | `DOMPurify.sanitize(html)` |
| NextAuth (or a secure auth system) for sessions and route protection | — |
| Verify authentication and authorization on sensitive API routes first | — |
| Secure headers: Content-Security-Policy, X-Frame-Options, X-Content-Type-Options | `next.config` headers |
| HTTPS in all production environments | — |
| Rate-limit API routes against abuse/DoS | — |
| No sensitive user data in browser `localStorage` | ❌ `localStorage.setItem('token', t)` |
| Encrypt sensitive data before storing it in databases | — |
| No internal errors or stack traces in API responses | see below |
| Keep dependencies updated; review new libraries before adding | — |
| Run regular security checks and vulnerability scans | — |

```ts
// ❌ leaks internals + raw HTML
return NextResponse.json({ error: err.stack }, { status: 500 })
<div dangerouslySetInnerHTML={{ __html: userBio }} />

// ✅ generic response, error logged; sanitized HTML
logger.error(err)
return NextResponse.json({ success: false, message: 'Internal server error' }, { status: 500 })
<div dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(userBio) }} />
```

---

### Security Checklist (per PR)

| Check | Status |
|---|---|
| No hardcoded credentials; secrets from env / secret manager (§5.3) | ☐ |
| Nothing secret committed to VCS (§5.3) | ☐ |
| AuthN/AuthZ implemented; RBAC applied (§5.3) | ☐ |
| JWTs signed with short expiry (§5.3) | ☐ |
| All user input validated (Zod) and sanitized (DOMPurify) (§5.3) | ☐ |
| `NEXT_PUBLIC_` only on safe values (§1.4, §5.3) | ☐ |
| Sensitive API routes check auth before processing (§5.3) | ☐ |
| CSP, X-Frame-Options, X-Content-Type-Options set (§5.3) | ☐ |
| HTTPS in production; rate limiting on API routes (§5.3) | ☐ |
| No sensitive data in localStorage; sensitive DB data encrypted (§5.3) | ☐ |
| No stack traces/internal errors in responses (§5.3) | ☐ |
| Dependencies reviewed, updated and scanned (§5.3) | ☐ |
