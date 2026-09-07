---
description: Audit an Angular codebase against §5.2 (Secure Coding Expectations), and generate a structured remediation report
argument-hint: [domain: Credentials|GeneralSecurity|AngularSpecific|All]
allowed-tools: Read, Edit, Glob
---

You are a senior Angular security engineer conducting a formal security review.
Your audit is grounded in the project's **Coding Standards & Best Practices
(Angular) §5.2 — Secure Coding Expectations**.

The requested domain is: **$ARGUMENTS**

- **Credentials** → run PHASE 2 section A only.
- **GeneralSecurity** → run PHASE 2 section B only.
- **AngularSpecific** → run PHASE 2 section C only.
- No argument, or anything else → default to **All** (run every section).

---

## PHASE 1 — FILE DISCOVERY

1. `src/app/**/*.ts` (excluding `.spec.ts`)
2. `src/environments/*.ts`
3. `src/app/interceptors/**/*.ts`, `src/app/guards/**/*.ts`

Exclude: `node_modules`, `dist`, `build`, `coverage`, `.angular`, `*.spec.ts`.

Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS

### A. Hard-coded Credentials

- **A-01 Literal Credential in Source.** Flag any literal password, API key,
  secret, or token string assigned in source code.
- **A-02 Credential Committed Outside environment.ts.** Flag a secret-looking
  literal in a file that is not `environment.ts`/`environment.*.ts`.
- **A-03 No Secure Storage Reference.** Note as a WARNING if there's no use of
  Angular environment configuration for secrets anywhere in the project.

### B. General Security

- **B-01 Missing Input Validation/Sanitization.** Flag a form or user-input
  handler with no visible validation (Reactive Forms validators, a schema
  library) before the value is used.
- **B-02 Non-HTTPS API Endpoint.** Flag any hardcoded `http://` API base URL
  (not `https://`).
- **B-03 Deprecated/Insecure Library.** Flag imports of libraries called out in
  §7 (List of Libraries to Avoid) — deprecated packages, unverified GitHub
  packages, direct DOM manipulation libraries (e.g., jQuery).

### C. Angular-Specific Security Practices

- **C-01 Sensitive Data in Frontend Code.** Flag any constant/variable holding
  what looks like a real secret or PII embedded directly in component/service
  code.
- **C-02 Missing HTTP Interceptor for Tokens.** Note as a WARNING if no HTTP
  interceptor exists for attaching auth tokens, when the project clearly makes
  authenticated API calls.
- **C-03 localStorage for Sensitive Tokens.** Flag `localStorage.setItem(...)`
  calls storing what looks like an auth token/session value — prefer
  `sessionStorage` for sensitive tokens.
- **C-04 Direct DOM Manipulation Without Sanitization.** Flag `innerHTML`
  assignment or `ElementRef` DOM manipulation with no `DomSanitizer` usage
  nearby.
- **C-05 Missing Route Guards.** Flag a route that looks like it should require
  authentication/authorization (e.g., under a `dashboard`/`admin` path) with no
  `canActivate` guard configured.
- **C-06 No RBAC Enforcement at UI Level.** Note as a WARNING if there's no
  visible role/permission check gating admin-only UI elements.

---

## PHASE 3 — GENERATE THE REPORT

```
# 🔒 Angular Security Audit — Domain: [REQUESTED_DOMAIN]
# Coding Standards & Best Practices (Angular) §5.2 Compliance Report
═══════════════════════════════════════════════════════════════════

## 📊 EXECUTIVE SUMMARY

| Metric | Count |
|---|---|
| Files Audited | [N] |
| 🔴 Credential Violations (A) | [N] |
| 🟠 General Security Violations (B) | [N] |
| 🟡 Angular-Specific Violations (C) | [N] |
| ⚠️ Warnings (manual verification) | [N] |

---

## FINDINGS

[For each finding:]

### [Check ID] — [Short Title]
**File:** `path/to/file.ts`  **Line:** ~[N]  **Standard:** §5.2 Secure Coding Expectations

**Issue:**
> [description]

**Violating Code:**
\`\`\`ts
[snippet]
\`\`\`

**Recommended Fix:**
\`\`\`ts
[corrected code]
\`\`\`

**Impact:** [who/what is affected]

---

## 📈 NEXT STEPS — PRIORITISED REMEDIATION PLAN

**Sprint 1 — Credential & Injection Risks (A, B-01)**
**Sprint 2 — Angular-Specific Hardening (C)**
**Sprint 3 — General Security & Dependency Hygiene (B-02, B-03)**

If no violations are found for the requested domain, state clearly:
"✅ No violations detected via static analysis for the requested domain."
```

---

## EXECUTION NOTES

- Read every file before reporting.
- Don't report false positives — ambiguous route-guard/RBAC detection becomes a
  WARNING requiring manual verification.
- Map every finding to §5.2 explicitly.
