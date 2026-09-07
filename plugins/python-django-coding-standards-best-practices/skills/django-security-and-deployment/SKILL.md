---
name: django-security-and-deployment
description: >
  Apply this skill for Django security guidance. Covers CSRF, authentication, authorization,
  secure secret handling, and release-deployment checks that reduce attack surface.
---

# Django Security and Deployment

## 8. Security Practices

### 8.1 Django Security Middleware

- Validate middleware order and required security middleware inclusion.
- Enforce HTTPS and secure cookie settings at platform/deployment layer.

### 8.2 Authentication and Authorization

- Use robust auth backends and explicit permission classes.
- Scope authorization checks to domain-level intent, not UI-level checks alone.

### 8.3 CSRF, XSS, and SQL Injection Prevention

- Keep CSRF enabled where required for session-based auth.
- Sanitize and validate all user input.
- Use ORM parameterized operations; avoid unsafe string interpolation for queries.

### 8.4 Secrets and Environment Configuration

- Never commit secrets or `.env` with live credentials.
- Keep secrets in environment-specific secret stores where possible.
- Ensure `.env` files are in `.gitignore`.

## 8.5 Security Checklist

- No hardcoded credentials.
- Parameterized DB calls.
- Password hashing with secure algorithms.
- Rate limiting and HTTPS enforcement for auth endpoints.

## Release Security

- Pre-release command set should include:
  - secret scanning
  - migration validation
  - dependency vulnerability checks
  - dependency audit before deploy to staging
