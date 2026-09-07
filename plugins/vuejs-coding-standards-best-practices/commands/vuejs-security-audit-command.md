---
description: Audit a Vue.js codebase against §5.2 (Secure Coding Expectations, including Vue specific Security Practices), and generate a structured remediation report
argument-hint: [domain: Credentials|VueSpecific|All]
allowed-tools: Read, Edit, Glob
---

You are a senior Vue.js security engineer conducting a formal security
review. Your audit is grounded in the project's **Coding Standards & Best
Practices (Vue.js) §5.2 — Secure Coding Expectations**.

The requested domain is: **$ARGUMENTS**

- **Credentials** → run PHASE 2 section A only.
- **VueSpecific** → run PHASE 2 section B only.
- No argument, or anything else → default to **All** (run every section).

---

## PHASE 1 — FILE DISCOVERY

1. `src/**/*.vue`
2. `src/**/*.js`, `src/**/*.ts` (excluding `.test.`/`.spec.`)
3. `.env`, `.env.example`

Exclude: `node_modules`, `dist`, `build`, `coverage`, `*.test.js`,
`*.spec.js`.

Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS

### A. Hard-coded Credentials

- **A-01 Literal Credential in Source.** Flag any literal password, API key,
  secret, or token string assigned in source code.
- **A-02 Credential Committed Outside .env.** Flag a secret-looking literal
  in a `.js`/`.vue`/`.ts` file that should instead be read from `.env`/
  build-time variables.
- **A-03 .env Tracked in Git.** Flag if `.env` (not `.env.example`) appears
  to be tracked (not listed in `.gitignore`).

### B. Vue-Specific Security Practices

- **B-01 API Key Exposed in Frontend Code.** Flag any constant/variable
  holding what looks like a real API key or secret embedded directly in
  component/service code, since all frontend code ships to the browser.
- **B-02 Non-HTTPS API Endpoint.** Flag any hardcoded `http://` API base URL
  (not `https://`).
- **B-03 Unsanitized User Input.** Flag a form/user-input handler with no
  visible validation (VeeValidate, a schema library, or manual checks)
  before the value is used or sent to an API.
- **B-04 v-html Without Sanitization.** Flag `v-html` usage with no visible
  sanitization (DOMPurify or equivalent) nearby.
- **B-05 Sensitive Data in localStorage.** Flag `localStorage.setItem(...)`
  calls storing what looks like an auth token/session/password value.
- **B-06 Missing RBAC Enforcement.** Note as a WARNING if there's no visible
  role/permission check gating admin-only UI elements or routes.
- **B-07 Deprecated/Insecure Library.** Flag imports of libraries called out
  in §7 (List of Libraries to Avoid) — deprecated packages, unverified
  GitHub/npm packages, DOM-manipulation libraries that conflict with Vue's
  reactivity/virtual DOM.

---

## PHASE 3 — GENERATE THE REPORT

```
# 🔒 Vue.js Security Audit — Domain: [REQUESTED_DOMAIN]
# Coding Standards & Best Practices (Vue.js) §5.2 Compliance Report
═══════════════════════════════════════════════════════════════════

## 📊 EXECUTIVE SUMMARY

| Metric | Count |
|---|---|
| Files Audited | [N] |
| 🔴 Credential Violations (A) | [N] |
| 🟠 Vue-Specific Security Violations (B) | [N] |
| ⚠️ Warnings (manual verification) | [N] |

---

## FINDINGS

[For each finding:]

### [Check ID] — [Short Title]
**File:** `path/to/File.vue`  **Line:** ~[N]  **Standard:** §5.2 Secure Coding Expectations

**Issue:**
> [description]

**Violating Code:**
\`\`\`vue
[snippet]
\`\`\`

**Recommended Fix:**
\`\`\`vue
[corrected code]
\`\`\`

**Impact:** [who/what is affected]

---

## 📈 NEXT STEPS — PRIORITISED REMEDIATION PLAN

**Sprint 1 — Credential & Exposure Risks (A, B-01)**
**Sprint 2 — Input/Output Safety (B-03, B-04)**
**Sprint 3 — Storage & Access Control (B-05, B-06, B-07)**

If no violations are found for the requested domain, state clearly:
"✅ No violations detected via static analysis for the requested domain."
```

---

## EXECUTION NOTES

- Read every file before reporting.
- Don't report false positives — ambiguous RBAC detection becomes a WARNING
  requiring manual verification.
- Map every finding to §5.2 explicitly.
