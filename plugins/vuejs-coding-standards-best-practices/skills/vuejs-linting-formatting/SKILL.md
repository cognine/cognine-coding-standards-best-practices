---
name: vuejs-linting-formatting
description: >
  Apply this skill when working on Vue.js projects that need guidance on
  linting, formatting, or code-quality tooling. Use this when a user asks
  which ESLint/Prettier setup to use or what static analysis/security
  scanning tools should be configured. Also trigger when reviewing project
  tooling config for compliance.
---

# Vue.js Linting, Formatting & Tooling Standards

Covers: the mandatory tooling every Vue.js project must use — mapped to §8
(Guidelines & Tools for Linting, Hinting, and Automated Formatting) of the
Coding Standards & Best Practices (Vue.js) document.

---

## §8.1 Mandatory Tools

Automated code quality tools must be used in all projects.

| Category | Tool |
|---|---|
| Linting | ESLint |
| Formatting | Prettier |
| Static Analysis | SonarQube (and other tools as adopted by the team) |
| Security Scanning | Snyk, `npm audit` |

```json
// package.json — minimum tooling scripts expected
{
  "scripts": {
    "lint": "eslint src --ext .vue,.js,.ts",
    "format": "prettier --write src"
  }
}
```

---

### Linting & Formatting Checklist (per PR)

| Check | Status |
|---|---|
| ESLint configured and passing (including `.vue` files) | ☐ |
| Prettier configured and passing | ☐ |
| Static analysis (SonarQube or equivalent) run on the change | ☐ |
| Security scan (Snyk/`npm audit`) run with no new high/critical findings | ☐ |
