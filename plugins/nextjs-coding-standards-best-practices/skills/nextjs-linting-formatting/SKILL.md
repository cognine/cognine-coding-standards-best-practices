---
name: nextjs-linting-formatting
description: >
  Apply this skill when setting up or reviewing linting, formatting, type-checking,
  static analysis or pre-commit tooling in a Next.js project: ESLint (Next.js
  config), Prettier, TypeScript strict mode (strict, noImplicitAny), Husky +
  lint-staged, SonarQube, npm audit/Snyk, or when someone wants to disable an
  ESLint rule or skip formatting.
---

# Next.js Linting, Formatting & Tooling

Covers: mandatory tools and linting/formatting guidelines — mapped to §8 (8.1–8.2)
of the Next.js Open Source Coding Standards document.

---

## §8.1 Mandatory tools

| Category | Tool |
|---|---|
| Linting | ESLint (Next.js recommended config) |
| Formatting | Prettier (JS, TS, JSON, CSS, Markdown) |
| Static analysis | SonarQube |
| Security scanning | npm audit, Snyk |
| Pre-commit hooks | Husky + lint-staged (ESLint + Prettier on staged files) |
| Type checking | TypeScript strict mode (`strict: true`, `noImplicitAny: true`) |

```jsonc
// ❌ tsconfig.json
{ "compilerOptions": {} }
// ✅
{ "compilerOptions": { "strict": true, "noImplicitAny": true } }
```

## §8.2 Guidelines

- Use the recommended Next.js ESLint config; resolve all errors before committing.
- Format JS, TS, JSON, CSS and Markdown with Prettier.
- Keep shared `.eslintrc` and `.prettierrc` at the repo root.
- Husky pre-commit runs lint-staged on modified files only; commits are blocked on lint errors.
- Integrate lint checks in CI/CD.
- Avoid disabling ESLint rules; if unavoidable, document the reason.
- Formatting is automated (Prettier + scripts), never manual.

```ts
// ❌
// eslint-disable-next-line @typescript-eslint/no-explicit-any
// ✅
// eslint-disable-next-line @typescript-eslint/no-explicit-any -- third-party typing is missing, tracked in #214
```

---

### Linting & Formatting Checklist (per PR)

| Check | Status |
|---|---|
| ESLint (Next.js config) passes with no errors (§8.1, §8.2) | ☐ |
| Prettier applied to all supported file types (§8.1, §8.2) | ☐ |
| `strict` and `noImplicitAny` enabled in tsconfig (§8.1) | ☐ |
| Husky + lint-staged configured; commits blocked on errors (§8.1, §8.2) | ☐ |
| Shared `.eslintrc` / `.prettierrc` at repo root (§8.2) | ☐ |
| Lint checks run in CI/CD (§8.2) | ☐ |
| Any disabled ESLint rule has a documented reason (§8.2) | ☐ |
| SonarQube and npm audit/Snyk configured (§8.1) | ☐ |
