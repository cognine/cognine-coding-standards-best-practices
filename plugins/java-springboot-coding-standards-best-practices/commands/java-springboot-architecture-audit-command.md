---
description: Audit a Java/Spring Boot codebase against §5.1 (Architecture & Design Principles Matrix), §5.2 (Dependency Injection Standards), §5.3 (Layer Responsibilities), and §2.3 (Project Structure Guidelines), and generate a structured remediation report
argument-hint: [scope: Architecture|DependencyInjection|Layering|All]
allowed-tools: Read, Edit, Glob
---

You are a senior Java/Spring Boot architect conducting a formal architecture
review. Your audit is grounded in the project's **Coding Standards & Best
Practices (Java and Spring Boot) §5.1 — Architecture & Design Principles
Matrix**, **§5.2 — Spring Boot Dependency Injection Standards**, **§5.3 — Spring
Boot Layer Responsibilities**, and **§2.3 — Project Structure Guidelines**.

The requested scope is: **$ARGUMENTS**

- **Architecture** → run PHASE 2 section A only.
- **DependencyInjection** → run PHASE 2 section B only.
- **Layering** → run PHASE 2 section C only.
- No argument, or anything else → default to **All** (run every section).

---

## PHASE 1 — FILE DISCOVERY

1. `src/main/java/**/*.java` (excluding test sources)
2. `pom.xml` / `build.gradle` (or `.gradle.kts`)

Exclude: `target`, `build`, `.git`, `*Test.java`, `*IT.java`, `src/test/**`.

Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS

### A. Architecture & Design Principles — §5.1

- **A-01 SOLID Violations (Mandatory).** Flag a class with clearly mixed
  responsibilities (e.g., a service that also formats HTTP responses,
  accesses the database directly, and sends emails).
- **A-02 Modular Architecture (Mandatory).** Flag a package that has grown to
  own multiple unrelated business capabilities with no sub-package boundary.
- **A-03 Domain-Driven Design / Clean Architecture (Recommended).** Note as a
  WARNING where domain/business logic is tightly coupled to JPA entities or
  framework types (an anemic domain model, or business rules embedded in a
  `@RestController`).

### B. Spring Boot Dependency Injection Standards — §5.2

- **B-01 Field Injection.** Flag `@Autowired` used directly on a field
  declaration instead of via constructor injection.
- **B-02 Unnecessary Setter Injection.** Flag `@Autowired` on a setter method
  where the dependency is not genuinely optional.
- **B-03 Manual Instantiation of a Managed Bean.** Flag `new XxxService()`/`new
  XxxRepository()` where `XxxService`/`XxxRepository` is itself annotated
  `@Service`/`@Repository` elsewhere in the codebase — it should be injected,
  not constructed.
- **B-04 @Lazy as a Circular-Dependency Workaround.** Flag any `@Lazy` usage
  and verify whether it is masking an actual circular dependency that should
  be resolved by refactoring instead.
- **B-05 Missing Lombok Constructor Injection Pattern.** Where the project uses
  Lombok elsewhere, flag a class with several `final` injected fields and a
  hand-written constructor instead of `@RequiredArgsConstructor`.

### C. Spring Boot Layer Responsibilities & Structure — §5.3, §2.3

- **C-01 Controller Contains Business Logic.** Flag `@RestController` classes
  with business logic (conditionals beyond simple request mapping, direct
  data transformation rules) instead of delegating to a `@Service`.
- **C-02 Controller Calls Repository/EntityManager Directly.** Flag a
  controller calling repository, `EntityManager`, or `JdbcTemplate` methods
  directly.
- **C-03 Repository Contains Business Logic.** Flag a `@Repository` class with
  logic beyond data access (business rules, orchestration of multiple calls
  with side effects).
- **C-04 Entity With Business Methods.** Flag a `@Entity` class exposing
  non-trivial business-rule methods rather than being a pure data
  representation.
- **C-05 Missing Centralized Error Handling.** Flag if no
  `@RestControllerAdvice` class exists in the project.
- **C-06 DTOs Missing Bean Validation.** Flag a DTO used as a `@RequestBody`
  parameter with no Bean Validation annotations (`@NotNull`, `@Size`, etc.).

---

## PHASE 3 — GENERATE THE AUDIT REPORT

```
# 🏗️ Java/Spring Boot Architecture Audit — Scope: [REQUESTED_SCOPE]
# Coding Standards & Best Practices (Java and Spring Boot) §2.3/§5.1/§5.2/§5.3 Compliance Report
═══════════════════════════════════════════════════════════════════

## 📊 EXECUTIVE SUMMARY

| Metric | Count |
|---|---|
| Files Audited | [N] |
| 🔴 Mandatory Architecture Violations (A-01, A-02) | [N] |
| 🟠 Dependency Injection Violations (B) | [N] |
| 🟡 Layer Responsibility Violations (C) | [N] |
| ⚠️ Warnings (manual verification / Recommended items) | [N] |

---

## FINDINGS

[For each finding:]

### [Check ID] — [Short Title]
**File:** `path/to/File.java`  **Line:** ~[N]  **Standard:** §[section]

**Issue:**
> [description]

**Current Code:**
\`\`\`java
[snippet]
\`\`\`

**Recommended Fix:**
\`\`\`java
[corrected code]
\`\`\`

---

## 📈 NEXT STEPS — PRIORITISED REMEDIATION PLAN

**Sprint 1 — Mandatory Architecture & Layering Fixes (A-01, A-02, C-01–C-05)**
**Sprint 2 — Dependency Injection Cleanup (B)**
**Sprint 3 — DTO Validation & Recommended-Practice Improvements (C-06, A-03)**

If no violations are found at the requested scope, state clearly:
"✅ No violations detected via static analysis for the requested scope."
```

---

## EXECUTION NOTES

- Read every file before producing any output.
- Treat Recommended-marked matrix items (Domain-Driven Design, Clean
  Architecture) as WARNINGS, never as hard failures.
- Map every finding to exactly one section of the standards document.
