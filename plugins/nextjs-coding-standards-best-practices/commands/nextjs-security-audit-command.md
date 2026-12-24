---
description: Audit a Next.js codebase against §5.3 (Secure Coding Expectations, including Next.js Security Additions), and generate a structured remediation report
argument-hint: [domain: Credentials|AuthInput|ClientExposure|Headers|All]
allowed-tools: Read, Edit, Glob
---

You are a senior Next.js security engineer conducting a formal security review.
Your audit is grounded in the project's **Next.js Open Source Coding Standards §5.3 — Secure Coding Expectations** (and the `NEXT_PUBLIC_` rule in §1.4).

The requested domain is: **$ARGUMENTS**

- **Credentials** → section A only.
- **AuthInput** → section B only.
- **ClientExposure** → section C only.
- **Headers** → section D only.
- No argument, or anything else → **All**.

---

## PHASE 1 — FILE DISCOVERY

1. `src/**/*.ts`, `src/**/*.tsx` (and `app/`, `pages/` if outside `src/`)
2. `next.config.js` / `next.config.mjs` / `next.config.ts`, `middleware.ts`
3. `.env*`, `.gitignore`, `package.json`

Exclude: `node_modules`, `.next`, `dist`, `build`, `coverage`, test files.
Read every discovered file first.

---

## PHASE 2 — CHECKS

### A. Credentials
- **A-01 Literal credential (FAIL)** — password/API key/secret/token literals in source.
- **A-02 Committed env file (FAIL)** — `.env`/`.env.local` with real values not in `.gitignore`.
- **A-03 Secret manager (WARN)** — no reference to KMS/Azure Key Vault or similar.

### B. Authentication, Authorization & Input
- **B-01 Missing auth on sensitive route (FAIL)** — sensitive API route with no authentication/authorization check before processing.
- **B-02 JWT (FAIL)** — `jwt.sign` without `expiresIn`; unsigned tokens.
- **B-03 Zod validation (FAIL)** — API request data not validated with Zod.
- **B-04 Unsanitized HTML (FAIL)** — `dangerouslySetInnerHTML` or raw user input rendered without DOMPurify.
- **B-05 NextAuth / secure auth (WARN)** — custom ad-hoc session handling instead of NextAuth or a secure system.
- **B-06 Deprecated/eval (FAIL)** — `eval`, `new Function`, deprecated APIs.
- **B-07 Rate limiting (WARN)** — no rate limiting on API routes.

### C. Client exposure
- **C-01 NEXT_PUBLIC_ secrets (FAIL)** — `NEXT_PUBLIC_` on DB credentials, API keys, JWT secrets.
- **C-02 localStorage (FAIL)** — sensitive data stored in `localStorage`.
- **C-03 Error exposure (FAIL)** — stack traces/internal errors returned in API responses.
- **C-04 Unencrypted sensitive DB data (WARN)** — sensitive fields stored without encryption.

### D. Headers & transport
- **D-01 Secure headers (FAIL)** — Content-Security-Policy, X-Frame-Options, X-Content-Type-Options missing from `next.config`/middleware.
- **D-02 HTTPS (WARN)** — no HTTPS enforcement for production.
- **D-03 Dependencies (WARN)** — outdated packages / no vulnerability scan configured.

---

## PHASE 3 — GENERATE THE REPORT

```
# Next.js Security Audit
Domain: <domain>   Files scanned: <n>

## Executive Summary
| Severity | Count |
|---|---|
| FAIL | n |
| WARN | n |

## Findings
### [C-01] FAIL — <title>
- File: path:line   - Standard: §5.3
- Issue / Violating snippet / Fixed snippet / Impact

## File-by-file summary
| File | FAIL | WARN |

## Remediation guide (Credentials, Auth & Input, Client Exposure, Headers)

## Prioritised next steps (FAIL first; rotate any exposed secret immediately)
```

---

## EXECUTION NOTES

Read every file before reporting. Never print a discovered secret value in full — mask it. Ambiguous cases are WARNINGS. Map each finding to §5.3 (or §1.4 for NEXT_PUBLIC_). Read-only unless the user asks for fixes.
