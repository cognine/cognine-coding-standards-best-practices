---
name: angular-linting-formatting
description: >
  Apply this skill when working on Angular projects that need guidance on
  linting, formatting, or code-quality tooling. Use this when a user asks
  which ESLint/Prettier setup to use, what static analysis or security
  scanning tools should be configured, or how to check bundle size. Also
  trigger when reviewing project tooling config for compliance.
---

# Angular Linting, Formatting & Tooling Standards

Covers: the mandatory tooling every Angular project must use — mapped to §8
(Guidelines & Tools for Linting, Hinting, and Automated Formatting) of the
Coding Standards & Best Practices (Angular) document.

---

## §8.1 Mandatory Tools

Automated code quality tools must be used in all Angular projects.

| Category | Tool |
|---|---|
| Linting | ESLint |
| Formatting | Prettier |
| Static Analysis | SonarQube (and other tools as adopted by the team) |
| Security Scanning | Snyk, `npm audit` |
| Bundle Analysis | source-map-explorer / webpack-bundle-analyzer |

```json
// package.json — minimum tooling scripts expected
{
  "scripts": {
    "lint": "eslint src --ext .ts",
    "format": "prettier --write src",
    "analyze": "source-map-explorer dist/**/*.js"
  }
}
```

---

### Linting & Formatting Checklist (per PR)

| Check | Status |
|---|---|
| ESLint configured and passing | ☐ |
| Prettier configured and passing | ☐ |
| Static analysis (SonarQube or equivalent) run on the change | ☐ |
| Security scan (Snyk/`npm audit`) run with no new high/critical findings | ☐ |
| Bundle size checked when the change adds a new dependency or large asset | ☐ |
