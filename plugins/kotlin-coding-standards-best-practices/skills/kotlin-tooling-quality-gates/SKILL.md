---
name: kotlin-tooling-quality-gates
description: >
  Apply this skill when setting up or reviewing Kotlin linting, formatting, code
  review, testing requirements, or the pre-release compliance checklist. Use it when
  a user asks which lint/format tool to use, how many reviewers a PR needs, whether
  unit tests are mandatory, or whether a project is ready for release. Also trigger
  when reviewing a Kotlin project for tooling setup or release readiness.
---

# Kotlin Tooling, Code Review, Testing & Compliance

Covers: mandatory tools, code review gates, testing standards, compliance checklist
— mapped to §12, §16, §17 and §18 of the Kotlin Coding Standards document.

---

## §12 Linting, Hinting & Automated Formatting

Automated code-quality tools must be used in all projects.

| Category | Tool |
|---|---|
| Linting | ktlint |
| Formatting | ktfmt |
| Security Scanning | Dependency Check |

The document names no tool for Static Analysis; do not invent one.

## §16 Code Review & Quality Gates

| Requirement | Standard |
|---|---|
| Reviewers | 2 |
| Performance | Optimized |
| Code Quality | No lint issues |

## §17 Testing Standards

| Test Type | Requirement |
|---|---|
| Unit Testing | Mandatory |
| UI Testing | Recommended |

## §18 Compliance Checklist (before product release)

| Category | Requirement |
|---|---|
| Performance | Optimized |
| Security | No hardcoded secrets |
| Testing | Coverage met |
| Architecture | Clean architecture followed |

---

### Tooling & Quality Checklist (per PR / release)

| Check | Status |
|---|---|
| ktlint passes (§12) | ☐ |
| ktfmt formatting applied (§12) | ☐ |
| Dependency Check scan run (§12) | ☐ |
| 2 reviewers approved (§16) | ☐ |
| Performance optimized (§16, §18) | ☐ |
| No lint issues (§16) | ☐ |
| Unit tests written (§17) | ☐ |
| UI tests considered (§17) | ☐ |
| No hardcoded secrets (§18) | ☐ |
| Coverage met (§18) | ☐ |
| Clean architecture followed (§18) | ☐ |
