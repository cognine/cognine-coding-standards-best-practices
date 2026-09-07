---
description: Audit an Express.js codebase against §5.2 (Secure Coding Expectations), and generate a structured remediation report
argument-hint: [domain: Credentials|InputValidation|Headers|All]
allowed-tools: Read, Edit, Glob
---

You are a senior Node.js/Express security engineer conducting a formal security
review. Your audit is grounded in the project's **Coding Standards & Best Practices
(Express Js) §5.2 — Secure Coding Expectations**.

The requested domain is: **$ARGUMENTS**

- **Credentials** → run PHASE 2 section A only.
- **InputValidation** → run PHASE 2 section B only.
- **Headers** → run PHASE 2 section C only.
- No argument, or anything else → default to **All** (run every section).

---

## PHASE 1 — FILE DISCOVERY

1. `src/**/*.js`, `src/**/*.ts` (or the repo's actual source root)
2. `app.js`, `server.js` (or `.ts` equivalents) — the app entry point
3. `.env`, `.env.example`
4. `package.json`

Exclude: `node_modules`, `dist`, `build`, `coverage`, `*.test.js`, `*.spec.js`,
`tests/`.

Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS

### A. Hard-coded Credentials

- **A-01 Literal Credential in Source.** Flag any literal password, API key,
  secret, or token string assigned in source code.
- **A-02 Credential in .env Committed to Git.** Flag if `.env` (not
  `.env.example`) appears tracked (not listed in `.gitignore`).
- **A-03 No Secret Manager Reference.** Note as a WARNING if there is no
  reference anywhere to a cloud secret manager (KMS, Azure Key Vault, etc.).

### B. Authentication, Authorization & Input Validation

- **B-01 Missing Auth/Authz Check.** Flag a route/controller performing a
  state-changing or data-returning operation with no visible authentication
  middleware or authorization check in its chain.
- **B-02 Unsigned/Long-Lived JWT.** Flag JWT creation with no `expiresIn`
  option, or an unusually long one.
- **B-03 Missing Input Validation.** Flag a route/controller reading
  `req.body`/`req.query`/`req.params` and passing them to a DB call or business
  logic function with no schema validation in between.
- **B-04 SQL Injection via String Building.** Flag SQL built via string
  concatenation/template literals instead of parameterized queries or ORM
  methods.
- **B-05 Missing CSRF Protection.** Flag session-based auth flows with no CSRF
  middleware.
- **B-06 Unrestricted File Upload.** Flag a `multer` upload configuration with
  no file-type or size restriction.
- **B-07 Error Response Leaks Internals.** Flag any error response embedding
  `err.stack`/`err.message`/a raw error object.
- **B-08 Logging Sensitive Data.** Flag any log statement including
  password/token/PII values directly.
- **B-09 Deprecated/Insecure Function Usage.** Flag deprecated Node/Express APIs
  or known-insecure patterns (`eval`, unsanitized `child_process.exec`).

### C. Security Headers & Network-Level Protections

- **C-01 Missing helmet().** Flag if the app entry point does not apply
  `helmet()` middleware.
- **C-02 Missing Rate Limiting.** Flag if no `express-rate-limit` (or
  equivalent) is configured on public API endpoints.
- **C-03 Unrestricted CORS.** Flag `cors()` used with no origin restriction.

---

## PHASE 3 — GENERATE THE REPORT

```
# 🔒 Express.js Security Audit — Domain: [REQUESTED_DOMAIN]
# Coding Standards & Best Practices (Express Js) §5.2 Compliance Report
═══════════════════════════════════════════════════════════════════

## 📊 EXECUTIVE SUMMARY

| Metric | Count |
|---|---|
| Files Audited | [N] |
| 🔴 Credential Violations (A) | [N] |
| 🟠 Auth/Input-Validation Violations (B) | [N] |
| 🟡 Header/Network Violations (C) | [N] |
| ⚠️ Warnings (manual verification) | [N] |

---

## FINDINGS

[For each finding:]

### [Check ID] — [Short Title]
**File:** `path/to/file.js`  **Line:** ~[N]  **Standard:** §5.2 Secure Coding Expectations

**Issue:**
> [description]

**Violating Code:**
\`\`\`js
[snippet]
\`\`\`

**Recommended Fix:**
\`\`\`js
[corrected code]
\`\`\`

**Impact:** [who/what is affected]

---

## 📈 NEXT STEPS — PRIORITISED REMEDIATION PLAN

**Sprint 1 — Credentials & Injection Risks (A, B-03, B-04)**
**Sprint 2 — Auth/Session Hardening (B-01, B-02, B-05, B-06)**
**Sprint 3 — Headers & Observability (C, B-07, B-08, B-09)**

If no violations are found for the requested domain, state clearly:
"✅ No violations detected via static analysis for the requested domain."
```

---

## EXECUTION NOTES

- Read every file before reporting.
- Don't report false positives — ambiguous auth-check detection becomes a WARNING.
- Map every finding to §5.2 explicitly.
