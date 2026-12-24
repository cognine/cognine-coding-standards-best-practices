---
name: nextjs-dependency-governance
description: >
  Apply this skill when choosing, adding, replacing or reviewing a library in a
  Next.js project. Use it when asked "which library should we use for forms /
  state / validation / dates / logging / testing / auth / ORM?", when a PR adds a
  package to package.json, or when someone proposes moment.js, Redux, an
  unmaintained or unverified GitHub package, or anything needing eval.
---

# Next.js Dependency Governance

Covers: approved libraries and libraries to avoid — mapped to §6 and §7 of the
Next.js Open Source Coding Standards document.

---

## §6 Approved libraries

| Category | Library | Purpose |
|---|---|---|
| Framework | Next.js | Full-stack React framework (SSR/SSG) |
| UI library | React | UI components |
| Language | TypeScript | Type safety |
| HTTP client | Axios | External API calls |
| Validation | Zod / Yup | Request, form and API payload validation |
| Forms | React Hook Form | Form building and management |
| Server state | TanStack Query | Fetching, caching, synchronization |
| Global state | Zustand | Lightweight global state |
| Authentication | NextAuth | Auth and sessions |
| ORM | Prisma | Database interaction |
| Linting / Formatting | ESLint (Next.js config) / Prettier | Standards and formatting |
| Pre-commit | Husky + lint-staged | Automated pre-commit checks |
| Testing | Jest + React Testing Library | Unit and component tests |
| API mocking | MSW | Mock API requests in tests |
| Logging | Pino / Winston | Server-side logging |
| Sanitization | DOMPurify | Prevent XSS |
| Dates | Day.js / date-fns | Date formatting/manipulation |

Libraries must come from trusted repositories, be actively maintained and pass vulnerability scans.

## §7 Libraries to avoid

| Avoid | Reason |
|---|---|
| Deprecated libraries | No longer maintained |
| Unverified GitHub packages | Security risk (poor docs, no updates in <1.5 yrs, many open/stale issues) |
| Restrictive licenses | Legal risk |
| Known vulnerabilities | Security risk |
| Unmaintained ORM frameworks | Compatibility issues |
| Legacy crypto libraries | Insecure encryption |
| moment.js | Deprecated; use Day.js or date-fns (lighter, tree-shakeable) |
| Redux (unless justified) | Prefer Zustand or TanStack Query |
| Eval-based libraries | Unsafe runtime practices |

```ts
// ❌
import moment from 'moment'
import { createStore } from 'redux'
// ✅
import dayjs from 'dayjs'
import { create } from 'zustand'
```

---

### Dependency Checklist (per PR)

| Check | Status |
|---|---|
| New library is on the approved list or has been reviewed/approved (§6, §5.3) | ☐ |
| Source trusted, actively maintained, vulnerability-scanned (§6) | ☐ |
| Not deprecated / unverified / restrictively licensed / vulnerable (§7) | ☐ |
| No moment.js — Day.js or date-fns used (§7) | ☐ |
| No Redux unless justified (§7) | ☐ |
| No eval-based or legacy crypto libraries (§7) | ☐ |
