---
description: Audit a Java/Spring Boot codebase against §5.5 (Secure Coding Expectations, including Java & Spring Boot Security Standards), and generate a structured remediation report
argument-hint: [domain: Credentials|AuthNAuthZ|InputValidation|All]
allowed-tools: Read, Edit, Glob
---

You are a senior Java/Spring Boot security engineer conducting a formal
security review. Your audit is grounded in the project's **Coding Standards &
Best Practices (Java and Spring Boot) §5.5 — Secure Coding Expectations**.

The requested domain is: **$ARGUMENTS**

- **Credentials** → run PHASE 2 section A only.
- **AuthNAuthZ** → run PHASE 2 section B only.
- **InputValidation** → run PHASE 2 section C only.
- No argument, or anything else → default to **All** (run every section).

---

## PHASE 1 — FILE DISCOVERY

1. `src/main/java/**/*.java` (excluding test sources)
2. `src/main/resources/application*.yml` / `.properties`
3. Security configuration classes (`*SecurityConfig.java` or similar)

Exclude: `target`, `build`, `.git`, `*Test.java`, `*IT.java`, `src/test/**`.

Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS

### A. Hard-coded Credentials

- **A-01 Literal Credential in Source.** Flag any literal password, API key,
  secret, or token string assigned in Java source code.
- **A-02 Credential in application.yml Checked Into Git.** Flag a
  secret-looking literal in `application.yml`/`application.properties` with
  no evidence of externalization (Spring Cloud Config, AWS SSM, Azure Key
  Vault, Kubernetes Secrets, or `@ConfigurationProperties` bound to an env
  var).
- **A-03 Scattered @Value for Secrets.** Flag `@Value("${...}")` used to pull
  in what looks like a secret, where `@ConfigurationProperties` would
  centralize and validate it better.

### B. Authentication & Authorization

- **B-01 Missing Spring Security.** Flag if the project exposes HTTP
  endpoints with no Spring Security dependency/configuration at all.
- **B-02 Missing Method-Level Security.** Flag a sensitive operation
  (delete, admin action) with no `@PreAuthorize` (or equivalent) check.
- **B-03 Unsigned/Long-Lived JWT.** Flag JWT creation with no expiration
  configured, or an unusually long one.
- **B-04 Plaintext Password Storage.** Flag password persistence with no
  `PasswordEncoder` (BCrypt) in the code path.
- **B-05 CSRF Misconfiguration.** Flag CSRF disabled (`csrf().disable()`) in
  an application that also uses session-based (cookie) authentication rather
  than pure stateless JWT.
- **B-06 Wildcard CORS.** Flag `@CrossOrigin(origins = "*")` or
  `allowedOrigins("*")`.

### C. Input Validation & Injection Prevention

- **C-01 SQL Built via String Concatenation.** Flag SQL statements built by
  concatenating strings/variables instead of parameterized queries or the
  JPA Criteria API.
- **C-02 Missing Bean Validation.** Flag `@RequestBody` DTO parameters with
  no `@Valid`/`@Validated` annotation.
- **C-03 Unencoded Output.** Flag user-supplied data rendered directly into a
  response (e.g., string concatenation into an HTML/JSON body) without
  encoding.
- **C-04 Deprecated/Insecure Function Usage.** Flag use of deprecated
  Java/Spring APIs or known-insecure patterns.

---

## PHASE 3 — GENERATE THE REPORT

```
# 🔒 Java/Spring Boot Security Audit — Domain: [REQUESTED_DOMAIN]
# Coding Standards & Best Practices (Java and Spring Boot) §5.5 Compliance Report
═══════════════════════════════════════════════════════════════════

## 📊 EXECUTIVE SUMMARY

| Metric | Count |
|---|---|
| Files Audited | [N] |
| 🔴 Credential Violations (A) | [N] |
| 🟠 AuthN/AuthZ Violations (B) | [N] |
| 🟡 Input Validation Violations (C) | [N] |
| ⚠️ Warnings (manual verification) | [N] |

---

## FINDINGS

[For each finding:]

### [Check ID] — [Short Title]
**File:** `path/to/File.java`  **Line:** ~[N]  **Standard:** §5.5 Secure Coding Expectations

**Issue:**
> [description]

**Violating Code:**
\`\`\`java
[snippet]
\`\`\`

**Recommended Fix:**
\`\`\`java
[corrected code]
\`\`\`

**Impact:** [who/what is affected]

---

## 📈 NEXT STEPS — PRIORITISED REMEDIATION PLAN

**Sprint 1 — Credentials & Injection Risks (A, C-01, C-02)**
**Sprint 2 — AuthN/AuthZ Hardening (B)**
**Sprint 3 — Output Encoding & Dependency Hygiene (C-03, C-04)**

If no violations are found for the requested domain, state clearly:
"✅ No violations detected via static analysis for the requested domain."
```

---

## EXECUTION NOTES

- Read every file before reporting.
- Don't report false positives — ambiguous method-level-security detection
  (B-02) becomes a WARNING requiring manual verification.
- Map every finding to §5.5 explicitly.
