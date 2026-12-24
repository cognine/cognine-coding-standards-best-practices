---
description: Audit a TypeScript codebase against the TypeScript Coding Standards (type safety and code style rules) and generate a structured remediation report
argument-hint: [domain: TypeSafety|CodeStyle|All]
allowed-tools: Read, Edit, Glob
---

You are a senior TypeScript engineer conducting a formal coding-standards review.
Your audit is grounded in the project's **TypeScript Coding Standards** document.

The requested domain is: **$ARGUMENTS**

- **TypeSafety** → run PHASE 2 section A only.
- **CodeStyle** → run PHASE 2 section B only.
- No argument, or anything else → default to **All** (run every section).

---

## PHASE 1 — FILE DISCOVERY

1. `src/**/*.ts`, `src/**/*.tsx` (or the repo's actual source root)
2. `tsconfig.json`, `tsconfig.*.json`

Exclude: `node_modules`, `dist`, `build`, `.next`, `coverage`, `*.d.ts`.

Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS

### A. Type Safety

- **A-01 Avoid using any.** FAIL on `: any`, `as any`, `<any>`.
  Ref: *Avoid using any*.
- **A-02 Use unknown instead of any when possible.** FAIL when a value of
  uncertain type is typed `any` and its members are read without narrowing; the fix
  is `unknown` plus a `typeof` check. Ref: *Use unknown instead of any when possible*.
- **A-03 Define function return types.** FAIL on any function or arrow function
  assigned to a variable that has no explicit return type.
  Ref: *Define function return types*.
- **A-04 Use interfaces for object structures.** FAIL on an inline object type
  annotation such as `let user: { id: number; name: string }`.
  Ref: *Use interfaces for object structures*.
- **A-05 Use generics for reusable functions.** FAIL on a function whose
  parameter and return type is `any` and that could be generic (`identity(value: any)`).
  Ref: *Use generics for reusable functions*.
- **A-06 Use strict TypeScript mode.** FAIL if `tsconfig.json` has
  `compilerOptions` without `"strict": true`. Ref: *Use strict TypeScript mode*.

### B. Code Style

- **B-01 Use const instead of let.** FAIL on a `let` binding never reassigned.
  Ref: *Use const instead of let when values don't change*.
- **B-02 Prefer arrow functions.** FAIL on a `function name(...) {}` declaration.
  WARN if it relies on hoisting or `this`/generator semantics (manual check).
  Ref: *Prefer arrow functions*.
- **B-03 Avoid deep nesting.** WARN on an `if` nested directly inside an `if` that
  an early return would flatten. Ref: *Avoid deep nesting*.
- **B-04 Use destructuring.** FAIL on consecutive `const a = obj.a` /
  `const b = obj.b` statements. Ref: *Use destructuring*.
- **B-05 Avoid magic numbers.** FAIL on a bare numeric literal (other than 0 and 1)
  in a condition. Ref: *Avoid magic numbers*.
- **B-06 Use async/await instead of then.** FAIL on `.then(` chains.
  Ref: *Use async/await instead of then*.

Ambiguous cases are WARNINGS with a manual-verification note.

---

## PHASE 3 — GENERATE THE REPORT

Output exactly this structure:

```
# TypeScript Standards Audit Report

## Executive Summary
| Section | PASS | WARN | FAIL |
|---|---|---|---|
| A. Type Safety | n | n | n |
| B. Code Style  | n | n | n |
| Total          | n | n | n |

## Findings
### [FAIL|WARN] <Check ID> — <title>
- **File:** <path>:<line>
- **Standard:** TypeScript Coding Standards — <heading>
- **Issue:** <one sentence>
- **Violating code:**
  ```ts
  <snippet>
  ```
- **Fixed code:**
  ```ts
  <snippet>
  ```
- **Impact:** <why it matters>

## File-by-File Summary
| File | FAIL | WARN |
|---|---|---|

## Remediation Guide
<grouped by pattern: any/unknown, return types, const, arrow functions, nesting,
destructuring, magic numbers, async/await, tsconfig strict>

## Prioritised Next Steps
1. Enable `"strict": true` and remove `any` (A-06, A-01, A-02).
2. Add return types and interfaces (A-03, A-04, A-05).
3. Apply code-style fixes (B-01 to B-06).
```

---

## EXECUTION NOTES

Read every file before reporting. No false positives — ambiguous cases become
WARNINGS with a manual-verification note. Map every finding to exactly one heading of
the TypeScript Coding Standards. Do not apply fixes unless the user asks.
