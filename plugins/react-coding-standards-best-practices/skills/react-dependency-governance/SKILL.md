---
name: react-dependency-governance
description: >
  Apply this skill whenever working on React.js projects that require guidance on
  dependency selection, library approval, or library avoidance. Use this when a user
  asks which libraries are approved for routing, state management, HTTP, UI, validation,
  forms, dates, or testing; whether a specific npm package is allowed; how to evaluate
  a new dependency; what categories of libraries to avoid; or how to audit project
  dependencies for security, licensing, or maintenance concerns. Also trigger when
  reviewing a package.json, a pull request adding new dependencies, or when a user asks
  "can I use X library in this project".
---

# React Dependency Governance

Covers: Approved libraries and their purpose, categories of libraries to avoid, and
dependency evaluation criteria — mapped to sections 6 and 7 of the React Coding
Standards.

---

## 6. Commonly Used & Approved Libraries / Dependencies

Use only the libraries from the approved list below. Every library added to a project
must come from a trusted repository, be actively maintained, and have passed
vulnerability scanning.

### Approved Library Registry

| Category | Library | Purpose |
|---|---|---|
| **Routing** | React Router | Client-side routing and navigation between views |
| **State Management** | Redux Toolkit / Zustand | Global application state and shared data |
| **HTTP Requests** | Axios | API calls and HTTP request/response handling |
| **UI Framework** | Material UI (MUI) / Ant Design | Pre-built UI components and responsive design system |
| **Validation** | Zod / Yup | Form input validation and schema validation rules |
| **Date Handling** | date-fns | Date parsing, formatting, and manipulation |
| **Utility Functions** | Lodash | Reusable utility functions for common operations |
| **Forms** | React Hook Form | Form state management and validation |
| **Testing** | Jest / React Testing Library | Unit and component testing of React applications |

> **Note:** Libraries and dependencies must satisfy all three of the following criteria
> before use: sourced from a **trusted repository**, **actively maintained**, and
> **passed vulnerability scanning** (via `npm audit` or Snyk).

---

### Library Selection Guidance

**Routing — React Router**

Use React Router for all client-side navigation. Implement route-level code splitting
with `React.lazy` (see `react-performance` skill).

```tsx
import { createBrowserRouter, RouterProvider } from 'react-router-dom';

const router = createBrowserRouter([
  { path: '/', element: <HomePage /> },
  { path: '/dashboard', element: <DashboardPage /> },
]);

<RouterProvider router={router} />
```

**State Management — Redux Toolkit / Zustand**

Choose based on app complexity (see `react-state-mgmt` skill):
- **Redux Toolkit** for large, complex apps with cross-feature state
- **Zustand** for lightweight apps or isolated feature stores

**HTTP — Axios**

Centralise all HTTP calls in the `services/` layer. Create a shared Axios instance
with base URL, interceptors, and error normalization (see `react-error-handling` skill).

```ts
// services/httpClient.ts
import axios from 'axios';

export const httpClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL,
  headers: { 'Content-Type': 'application/json' },
});
```

**Validation — Zod (preferred) or Yup**

Zod is preferred for TypeScript-first projects as it provides type inference directly
from schemas. Yup is acceptable for existing codebases already using it.

```ts
// Zod schema with inferred TypeScript type
import { z } from 'zod';

const UserSchema = z.object({
  email: z.string().email('Invalid email address'),
  age:   z.number().min(18, 'Must be 18 or older'),
});

type User = z.infer<typeof UserSchema>; // automatically typed
```

**Forms — React Hook Form**

Use React Hook Form for all form state management. Combine with Zod via
`@hookform/resolvers` for schema-driven validation.

```tsx
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';

function LoginForm() {
  const { register, handleSubmit, formState: { errors } } = useForm<LoginData>({
    resolver: zodResolver(LoginSchema),
  });

  return (
    <form onSubmit={handleSubmit(onSubmit)}>
      <input {...register('email')} />
      {errors.email && <span role="alert">{errors.email.message}</span>}
      <button type="submit">Login</button>
    </form>
  );
}
```

**Date Handling — date-fns**

Prefer `date-fns` over `moment.js` (deprecated, large bundle) or native `Date` for
any non-trivial date operations.

```ts
import { format, addDays, isAfter } from 'date-fns';

const formatted = format(new Date(), 'yyyy-MM-dd');
const nextWeek  = addDays(new Date(), 7);
```

**Testing — Jest + React Testing Library**

All components must have unit tests using Jest and React Testing Library. Write tests
from the user's perspective — query by role, label, and text, not by CSS class or
internal implementation detail.

```tsx
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

test('submits the login form', async () => {
  render(<LoginForm onSubmit={mockSubmit} />);
  await userEvent.type(screen.getByLabelText('Email'), 'user@example.com');
  await userEvent.click(screen.getByRole('button', { name: 'Login' }));
  expect(mockSubmit).toHaveBeenCalledWith({ email: 'user@example.com' });
});
```

---

## 7. List of Libraries to Avoid

The following **categories** of libraries are prohibited. If a library falls into any of
these categories, it must not be added to the project regardless of familiarity or
convenience.

| Category | Reason | Examples / Signals |
|---|---|---|
| **Deprecated Libraries** | No longer maintained; accumulates unpatched CVEs over time | `moment.js`, `request`, `enzyme` |
| **Unverified GitHub Packages** | Security risk — poor documentation, no updates in 18+ months, high count of open/stale issues | Any package with no npm registry presence, or published directly from a fork |
| **Libraries with Restrictive Licenses** | Legal risk — some licenses (GPL, AGPL, SSPL) impose copyleft obligations on the consuming product | Check license via `license-checker` before adding |
| **Libraries with Known Vulnerabilities** | Direct security risk — exploitable CVEs may be present in the package or its transitive dependencies | Any package flagged by `npm audit` at high or critical severity |
| **Unverified npm Packages** | Lack of community support, poor documentation, and potential security risks | <100 weekly downloads, no TypeScript types, no maintained changelog |
| **DOM Manipulation Libraries** | Conflict with React's virtual DOM — direct DOM mutations bypass React's reconciler and cause unpredictable behaviour | jQuery, Vanilla JS DOM manipulation wrappers |

---

### Evaluating a New Dependency

Before adding any library not on the approved list, validate it against all of the
following criteria. All must pass before the library may be used.

| Criterion | Minimum Bar |
|---|---|
| **Repository activity** | Commits or releases within the last 12 months |
| **Issue health** | No large backlog of open critical/security issues |
| **Downloads** | Meaningful npm weekly download count (context-dependent, typically >10k/week) |
| **License** | MIT, Apache 2.0, BSD, or ISC — confirm with `npx license-checker` |
| **Vulnerability status** | Zero high or critical CVEs reported by `npm audit` or Snyk |
| **TypeScript support** | First-party types or `@types/` package available |
| **Bundle impact** | Check via bundlephobia.com — justify any addition >50KB gzipped |
| **Approval** | Reviewed and approved by tech lead before merging |

```bash
# Audit current dependencies
npm audit

# Check licenses of all installed packages
npx license-checker --summary

# Inspect bundle size before and after adding a library
npx bundlesize
```

---

### Dependency Governance Checklist (per PR adding dependencies)

| Check | Status |
|---|---|
| Library is on the approved list, or has received explicit tech lead approval | ☐ |
| Library is actively maintained (commits within 12 months) | ☐ |
| License is permissive (MIT / Apache 2.0 / BSD / ISC) | ☐ |
| `npm audit` run — no new high or critical vulnerabilities introduced | ☐ |
| TypeScript types available | ☐ |
| Bundle size impact assessed and justified | ☐ |
| No DOM manipulation library added | ☐ |
| No deprecated library added | ☐ |
