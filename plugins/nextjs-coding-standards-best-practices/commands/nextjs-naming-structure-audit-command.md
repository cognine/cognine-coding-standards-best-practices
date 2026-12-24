---
description: Audit a Next.js codebase against §2 (Naming Conventions, Folder and File Structure) and §3 (File Naming Conventions), and generate a structured remediation report
argument-hint: [scope: Naming|Structure|All]
allowed-tools: Read, Edit, Glob
---

You are a senior Next.js engineer conducting a naming and structure audit.
Your audit is grounded in the project's **Next.js Open Source Coding Standards §2 — Naming Conventions, Folder and File Structure** and **§3 — File Naming Conventions**.

The requested scope is: **$ARGUMENTS**

- **Naming** → run PHASE 2 section A only.
- **Structure** → run PHASE 2 section B only.
- No argument, or anything else → default to **All**.

---

## PHASE 1 — FILE DISCOVERY

1. `src/**/*.ts`, `src/**/*.tsx` (or the repo's real source root; include `app/` if outside `src/`)
2. `src/**/*.test.ts`, `src/**/*.test.tsx`, `**/__tests__/**`
3. The folder tree of `src/`

Exclude: `node_modules`, `.next`, `dist`, `build`, `out`, `coverage`.
Read every discovered file before producing output.

---

## PHASE 2 — CHECKS

### A. Naming (§2.1, §3.1, §3.2)

- **A-01 Component file/name (FAIL)** — React component files must be PascalCase and match the exported component (`LoginForm.tsx`). Next.js reserved files (`page.tsx`, `layout.tsx`, `route.ts`, …) are exempt.
- **A-02 Service/repository/util files (FAIL)** — must be camelCase (`userService.ts`, `userRepository.ts`, `formatDate.ts`).
- **A-03 Hook naming (FAIL)** — custom hooks and their files must start with `use` (`useAuth.ts`). Flag any function calling React hooks without the prefix.
- **A-04 Constants/enums (FAIL)** — UPPER_SNAKE_CASE (`MAX_RETRY_COUNT`); constants files camelCase or UPPER_SNAKE_CASE.
- **A-05 Types/interfaces (FAIL)** — PascalCase names; type files PascalCase or camelCase.
- **A-06 API route paths (FAIL)** — kebab-case (`/api/user-profile`); flag camelCase or snake_case segments in route folders and in client calls.
- **A-07 Test files (FAIL)** — `.test.ts` / `.test.tsx`, named after the source file, beside it or in `__tests__` (§3.1).
- **A-08 Meaningful names (WARN)** — flag unclear abbreviations (§3.1); needs manual confirmation.

### B. Structure (§2.2, §2.3)

- **B-01 Layer folders (WARN)** — services in `services/`, data access in `repositories/`, hooks in `hooks/`, types in `types/`, constants in `constants/`, third-party configs in `lib/`.
- **B-02 Circular dependencies (FAIL)** — trace imports between modules; flag cycles.
- **B-03 Business logic vs infrastructure (FAIL)** — services must not contain framework/transport code; repositories must not contain business rules.
- **B-04 Feature modules (WARN)** — `modules/<feature>/` should own its components, services, hooks and types; flag technology-based organization where feature-based is expected.
- **B-05 Crowded directories (WARN)** — many unrelated files in one folder.

PASS / WARN / FAIL: pass when no violation; ambiguous cases are WARN with a manual-verification note.

---

## PHASE 3 — GENERATE THE REPORT

```
# Next.js Naming & Structure Audit
Scope: <scope>   Files scanned: <n>

## Executive Summary
| Severity | Count |
|---|---|
| FAIL | n |
| WARN | n |
| PASS (checks) | n |

## Findings
### [A-03] FAIL — Hook not prefixed with use
- File: src/hooks/auth.ts:12
- Standard: §2.1 / §3.2
- Issue: ...
- Violating snippet: ...
- Fixed snippet: ...
- Impact: ...

## File-by-file summary
| File | FAIL | WARN |

## Remediation guide (by category: Components, Hooks, Types, Routes, Tests, Structure)

## Next steps (prioritised: FAIL first, then WARN)
```

---

## EXECUTION NOTES

Read every file before reporting. No false positives — ambiguous cases become WARNINGS. Map every finding to exactly one source section (§2.1, §2.3, §3.1 or §3.2). Read-only unless the user asks for fixes.
