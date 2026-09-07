---
name: fastapi-security-and-deployment
description: >
  Apply this skill for FastAPI and Python security posture. Covers input validation,
  secrets handling, dependency vulnerability checks, and secure deployment practices.
---

# FastAPI Security and Deployment

## 8. Security Practices

### 8.1 Input Validation and Sanitization

- Validate all external input with Pydantic models at boundary.
- Reject unknown fields when possible (`extra = forbit` style validation).
- Validate uploads with type, size, and MIME checks.

### 8.2 Secrets Management

- Never embed secrets in source code or committed env files.
- Use environment-specific secret stores in staging/prod.
- Rotate credentials and audit secret access.

### 8.3 Dependency Vulnerability Scanning

- Run dependency audit in CI and block high-severity vulnerabilities.
- Use pinned versions and periodic updates.

### 8.4 Secure Coding Checklist

- HTTPS enforcement, secure headers (CSP/HSTS where relevant), password and token storage policy,
  and structured logging without PII.

### FastAPI runtime notes

- Include explicit security dependencies for protected routes.
- Validate auth tokens and scopes per route group.
- Return consistent errors for auth and validation failures.
