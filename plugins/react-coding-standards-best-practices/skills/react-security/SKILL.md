---
name: react-security
description: >
  Apply this skill whenever working on React.js projects that require guidance on
  secure coding practices. Use this when a user asks about how to handle credentials,
  API keys, environment variables, authentication tokens, or sensitive data in a React
  app; how to protect against XSS, CSRF, or OWASP Top 10 vulnerabilities; whether to
  use dangerouslySetInnerHTML; how to sanitize user input; how to implement role-based
  access control; or how to audit and manage dependencies for security. Also trigger
  when reviewing React code for security issues or hardcoded secrets.
---

# React Secure Coding Expectations

Covers: Credentials management, OWASP protection, and React-specific security practices.

---

## 5.2 Secure Coding Expectations

Security must be treated as a first-class concern throughout all React projects.
The guidelines below are mandatory unless explicitly noted otherwise.

---

### Credential & Secret Management

| Rule | Guidance |
|---|---|
| No hardcoded credentials | Never embed passwords, API keys, or secrets directly in source code |
| Store credentials externally | Use secure environment configuration (`.env`, build-time variables, secrets managers) |
| Never commit secrets to VCS | Passwords and API keys must never be committed to Git, Bitbucket, or any version control system |
| Use `.env` files correctly | Add `.env` to `.gitignore`; use `.env.example` (with placeholder values only) for documentation |

```bash
# .env — never commit this file
REACT_APP_API_URL=https://api.example.com
REACT_APP_API_KEY=your_secret_key_here

# .env.example — commit this file as documentation
REACT_APP_API_URL=
REACT_APP_API_KEY=
```

---

### OWASP Top 10 Compliance

All React applications must be built with protection against the OWASP Top 10
vulnerabilities. Pay particular attention to:

- **A03 – Injection:** Sanitize all user input; never concatenate user data into
  queries or HTML strings
- **A01 – Broken Access Control:** Implement role-based access control (RBAC) on
  both frontend routes and backend API calls
- **A05 – Security Misconfiguration:** Ensure APIs use HTTPS only; disable
  debug endpoints in production
- **A06 – Vulnerable Components:** Regularly audit dependencies; see dependency
  scanning section below

Avoid using deprecated functions — they introduce security vulnerabilities,
performance issues, and compatibility risks.

---

### React-Specific Security Practices

#### API & Network Security

- **Never expose API keys in frontend code** — all secrets must live server-side or
  in environment variables injected at build time
- **Ensure all APIs use HTTPS** — reject or fail gracefully on HTTP endpoints
- **Prefer HTTP-only cookies for auth tokens** — they are inaccessible to JavaScript
  and therefore immune to XSS-based token theft
- **Avoid storing tokens in `localStorage`** — localStorage is accessible to any
  script on the page; use HTTP-only cookies or in-memory storage instead

#### Input Handling & XSS Prevention

- **Sanitize and validate all user input** on both client and server
- **Avoid `dangerouslySetInnerHTML`** — if you must render HTML, always sanitize
  first with DOMPurify

```tsx
// ❌ Dangerous — never do this
<div dangerouslySetInnerHTML={{ __html: userContent }} />

// ✅ Safe — sanitize before rendering
import DOMPurify from 'dompurify';
<div dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(userContent) }} />
```

#### CSRF Protection

- **Protect against CSRF attacks** by ensuring state-mutating API calls include
  CSRF tokens or rely on SameSite cookie attributes
- Use framework-level CSRF protection on the backend; validate `Origin` and
  `Referer` headers for sensitive operations

#### Access Control

- **Implement role-based access control (RBAC)** — restrict UI routes and features
  based on user roles
- Never rely solely on frontend guards — always enforce permissions on the backend API

#### Dependency Security

- **Regularly audit dependencies** using `npm audit`
- Integrate security scanning in CI/CD pipelines (e.g., Snyk)
- Do not use libraries with known vulnerabilities, restrictive licenses, or that
  have not been maintained for over 18 months

```bash
# Run after every dependency update
npm audit
npm audit fix
```

---

### Security Checklist (per feature/PR)

| Check | Status |
|---|---|
| No hardcoded secrets or API keys | ☐ |
| `.env` added to `.gitignore` | ☐ |
| All APIs called over HTTPS | ☐ |
| User input sanitized before render | ☐ |
| `dangerouslySetInnerHTML` avoided (or DOMPurify used) | ☐ |
| Auth tokens stored in HTTP-only cookies (not localStorage) | ☐ |
| RBAC enforced on protected routes | ☐ |
| `npm audit` run with no critical vulnerabilities | ☐ |
