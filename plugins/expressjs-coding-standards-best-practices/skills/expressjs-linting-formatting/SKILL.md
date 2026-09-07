---
name: expressjs-linting-formatting
description: >
  Apply this skill when working on Express.js/Node.js backend projects
  that need guidance on linting, formatting, or tooling configuration. Use
  this when a user asks which ESLint/Prettier rules to configure, how to
  set up pre-commit hooks, what npm scripts a project must have, or what
  editor/type-checking config to use. Also trigger when reviewing project
  tooling config (.eslintrc, .prettierrc, package.json scripts, Husky
  config) for compliance.
---

# Express.js Linting, Formatting & Tooling Standards

Covers: mandatory tooling, required ESLint rules, required npm scripts, and
pre-commit hook configuration — mapped to §8 (Guidelines & Tools for Linting,
Hinting, and Automated Formatting) of the Coding Standards & Best Practices
(Express Js) document.

---

## §8.1 Mandatory Tools

| Category | Tool |
|---|---|
| Linting | ESLint (with `eslint-plugin-security`, `eslint-plugin-import`) |
| Formatting | Prettier |
| Static Analysis | SonarQube |
| Security Scanning | Snyk, `npm audit` |
| Pre-commit Hooks | Husky + lint-staged |
| Editor Config | `.editorconfig` (`indent_style=space`, `indent_size=2`, `eol=lf`) |
| Dependency Audit | `npx depcheck`, `npm audit --audit-level=high` |
| Type Checking (if TS) | `typescript-eslint` with strict `tsconfig` |

## §8.2 Required ESLint Rules

- `"no-unused-vars": "error"` — fail builds on unused variables.
- `"no-implicit-globals": "error"` — prevent accidental global variable creation.
- `"no-empty": "error"` — no empty catch blocks.
- `eslint-plugin-import` with the `order` rule — enforce consistent import
  ordering.
- `eslint-disable` must be justified with a comment and scope-limited
  (`eslint-disable-next-line` only, not blanket file-level disables).

## §8.3 Required package.json Scripts

```json
{
  "scripts": {
    "lint": "eslint src --ext .js",
    "lint:fix": "eslint src --fix",
    "format": "prettier --write src",
    "format:check": "prettier --check src"
  }
}
```

## §8.4 Pre-commit Hook Configuration

```json
{
  "lint-staged": {
    "*.js": ["eslint --fix", "prettier --write"]
  }
}
```

```js
// ❌ Blanket, unjustified disable
/* eslint-disable */
const unused = doSomething();

// ✅ Scope-limited, justified
// eslint-disable-next-line no-unused-vars -- kept for upcoming feature flag rollout
const unused = doSomething();
```

---

### Linting & Formatting Checklist (per PR)

| Check | Status |
|---|---|
| ESLint (with security/import plugins) and Prettier configured and passing | ☐ |
| `no-unused-vars`, `no-implicit-globals`, `no-empty` all enforced | ☐ |
| Import order enforced via `eslint-plugin-import` | ☐ |
| Any `eslint-disable` is scope-limited and justified with a comment | ☐ |
| `lint`, `lint:fix`, `format`, `format:check` scripts exist in `package.json` | ☐ |
| Pre-commit hook (Husky + lint-staged) runs `eslint --fix` and `prettier --write` | ☐ |
| `.editorconfig` matches the standard (2-space indent, LF line endings) | ☐ |
| `npx depcheck` and `npm audit --audit-level=high` run clean | ☐ |
| TypeScript projects use `typescript-eslint` with strict `tsconfig` | ☐ |
