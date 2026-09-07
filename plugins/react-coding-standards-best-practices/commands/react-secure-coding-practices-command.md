---
description: Review React source code against security, performance, state management, and error handling coding practices from the project skill files and generate a prioritised findings report
argument-hint: [principle: Security | Performance | State Mgmt | Error Handling]
allowed-tools: Read, Edit, Glob
---

You are a senior React engineer conducting a formal coding practices review.
Your review is grounded in four project skill files that encode the team's standards:

| Skill File | Standards Covered |
|---|---|
| `react-security.md` | §5.2 — Secure Coding Expectations |
| `react-performance.md` | §5.3 — Performance Guidelines |
| `react-state-mgmt.md` | §5.5 — State Management Guidelines |
| `react-error-handling.md` | §5.7 — Error Handling Standards |

The principle(s) requested for review: **$ARGUMENTS**

Argument routing:
- `Security`      → run only **[SEC]** checks
- `Performance`   → run only **[PERF]** checks
- `State Mgmt`    → run only **[STATE]** checks
- `Error Handling`→ run only **[ERR]** checks
- Empty / unrecognised / `All` → run **ALL** check blocks

---

## PHASE 1 — LOAD SKILL FILE CONTEXT

Attempt to read each relevant skill file. Try these path patterns for each:

**react-security.md** (load when $ARGUMENTS is Security or All):
1. `.claude/skills/react-security/SKILL.md`
2. `.claude/skills/react-security.md`
3. `react-security.md`

**react-performance.md** (load when $ARGUMENTS is Performance or All):
1. `.claude/skills/react-performance/SKILL.md`
2. `.claude/skills/react-performance.md`
3. `react-performance.md`

**react-state-mgmt.md** (load when $ARGUMENTS is State Mgmt or All):
1. `.claude/skills/react-state-mgmt/SKILL.md`
2. `.claude/skills/react-state-mgmt.md`
3. `react-state-mgmt.md`

**react-error-handling.md** (load when $ARGUMENTS is Error Handling or All):
1. `.claude/skills/react-error-handling/SKILL.md`
2. `.claude/skills/react-error-handling.md`
3. `react-error-handling.md`

Use loaded content to confirm or extend the built-in check definitions below.
If a skill file is not found, use the built-in check definitions in this command.

---

## PHASE 2 — FILE DISCOVERY

Use Glob to discover all auditable source files. Run each pattern:

1. `src/**/*.tsx`
2. `src/**/*.ts`
3. `src/**/*.jsx`
4. `src/**/*.js`
5. `package.json` — for dependency-level checks (Security)
6. `src/**/index.ts` — for barrel file analysis (State Mgmt)
7. `src/store/**/*.ts` — for store structure (State Mgmt)
8. `src/**/*.css` — for focus / UI pattern checks (Performance)

Exclude: `node_modules`, `dist`, `build`, `.next`, `out`, `coverage`, `__mocks__`,
`*.test.*`, `*.spec.*`, `*.config.*`, `*.d.ts`, `package-lock.json`, `yarn.lock`

Read every file returned. Track filename and contents together.

---

## PHASE 3 — CODING PRACTICES ANALYSIS

Apply only the check blocks that correspond to `$ARGUMENTS`.
For each finding record: file path, approximate line number, check ID, severity, and description.

Severity levels used in this review:
- 🔴 **CRITICAL** — security vulnerability; exploitable; must fix immediately
- 🟠 **HIGH** — significant defect; degrades UX/reliability; fix before merge
- 🟡 **MEDIUM** — quality gap; fix in current sprint
- 🔵 **LOW** — best-practice improvement; address when convenient

---

### ══════════════════════════════════════════════════════════════
### [SEC] SECURITY — §5.2 Secure Coding Expectations
### ══════════════════════════════════════════════════════════════

#### SEC-001 · Hardcoded Credentials · 🔴 CRITICAL
Scan every non-comment, non-test line for:
- A variable whose name contains `apiKey`, `api_key`, `password`, `passwd`, `secret`,
  `token`, `auth_token`, `client_secret`, `private_key`, `access_key`, or `encryption_key`
  assigned to a string literal longer than 7 characters that does not start with
  `process.env`, `import.meta.env`, `config.`, or a placeholder word
  (`your`, `YOUR`, `example`, `xxx`, `changeme`, `placeholder`, `<`, `{`).
- A string literal matching a known service secret pattern:
  `AKIA[A-Z0-9]{16}` (AWS), `ghp_[a-zA-Z0-9]{36}` (GitHub PAT),
  `sk_live_[a-zA-Z0-9]{16,}` (Stripe), `AIza[0-9A-Za-z\-_]{35}` (Google),
  `xox[bpors]-[0-9A-Za-z\-]{10,}` (Slack), `eyJ` + base64 dots (JWT),
  `-----BEGIN PRIVATE KEY`, `mongodb://user:pass@`.
- A `.env` file (not `.env.example`) containing non-placeholder values.

**Fix required:** Replace every hardcoded value with `process.env.VARIABLE_NAME` or
`import.meta.env.VITE_VARIABLE_NAME`. Never commit secrets to version control.

---

#### SEC-002 · XSS via dangerouslySetInnerHTML · 🔴 CRITICAL
Flag every `dangerouslySetInnerHTML` occurrence where `DOMPurify.sanitize(...)` is NOT
called on the HTML string immediately before rendering.

Also flag:
- `DOMPurify` is imported but `.sanitize()` does not appear anywhere in the file.
- `.innerHTML =` direct assignment (bypasses React's virtual DOM).
- `document.write(` usage.

**Fix:**
```tsx
import DOMPurify from 'dompurify';
<div dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(userContent) }} />
```

---

#### SEC-003 · eval() and Dangerous Code Execution · 🔴 CRITICAL
Flag any `eval(`, `new Function(`, `setTimeout(string, `, or `setInterval(string, `
usage. All execute arbitrary strings as code and represent injection vectors.

---

#### SEC-004 · Auth Token in localStorage / sessionStorage · 🔴 CRITICAL
Flag any `localStorage.setItem(` or `sessionStorage.setItem(` where the key name
contains `token`, `jwt`, `auth`, `session`, `key`, `secret`, or `password`.

**Fix:** Store authentication state in HTTP-only cookies (set server-side) or
in memory (React state / Redux) — never in Web Storage which is accessible to
any script on the page and therefore XSS-vulnerable.

---

#### SEC-005 · HTTP (Not HTTPS) in API Calls · 🔴 CRITICAL
Flag any string literal containing `http://` (not `https://`) used in:
- `axios.create({ baseURL: 'http://...' })`
- `fetch('http://...')`
- Any `baseURL` or `baseUrl` configuration
- Any API endpoint constant

---

#### SEC-006 · API Key or Secret in URL Query String · 🔴 CRITICAL
Flag any URL string matching `?api_key=`, `?apikey=`, `?token=`, `?secret=`,
`?key=` followed by a non-placeholder value. Credentials in query strings are
logged in server logs, browser history, and proxy caches.

**Fix:** Send credentials in Authorization headers only:
```ts
headers: { Authorization: `Bearer ${token}` }
```

---

#### SEC-007 · Missing Input Validation and Sanitization · 🟠 HIGH
Flag forms and user-input handlers where:
- User-supplied values are passed directly to API calls without validation or trimming.
- A `<form>` submission handler calls an API with raw `formData` without schema
  validation (Zod or Yup) first.
- `e.target.value` is passed directly into a template string used in a URL or query.

---

#### SEC-008 · Missing Role-Based Access Control on Protected Routes · 🟠 HIGH
Flag protected route components (`PrivateRoute`, `ProtectedRoute`, `AuthRoute`,
`AdminRoute`) that:
- Check authentication state (`isAuthenticated`, `token`) but do NOT check user roles.
- Use only `!!token` or `user !== null` as the guard — no role verification.
- Are missing entirely from any route that renders admin panels or sensitive data.

**Fix:** Enforce RBAC on both the route guard AND the backend API — never rely
solely on the frontend check.

---

#### SEC-009 · Deprecated Functions Creating Vulnerabilities · 🟡 MEDIUM
Flag usage of:
- `componentWillMount`, `componentWillReceiveProps`, `componentWillUpdate`
  (deprecated lifecycle methods with known edge-case bugs).
- `ReactDOM.render(` (deprecated in React 18 — use `createRoot`).
- `findDOMNode(` — deprecated, breaks with Concurrent Mode.

---

#### SEC-010 · Content Security Policy — unsafe Directives · 🟠 HIGH
Flag any occurrence of `unsafe-inline` or `unsafe-eval` in source strings
(CSP header values, meta tags, or middleware configuration) that is not inside
a comment explaining why it is temporary.

---

### ══════════════════════════════════════════════════════════════
### [PERF] PERFORMANCE — §5.3 Performance Guidelines
### ══════════════════════════════════════════════════════════════

#### PERF-001 · React.lazy Without Suspense · 🟠 HIGH
Flag every `React.lazy(` call in a file that does not also contain `<Suspense`.
Every lazy-loaded component must be wrapped in a Suspense boundary:
```tsx
const Dashboard = React.lazy(() => import('./Dashboard'));
<Suspense fallback={<PageSpinner />}><Dashboard /></Suspense>
```

---

#### PERF-002 · Missing React.memo on Exported Components · 🟡 MEDIUM
In files located under `src/components/` or `src/features/*/components/`:
Flag any exported function component (`export function` or `export const =`) that:
- Receives props (has a Props type or destructured parameters)
- Is NOT wrapped in `React.memo()`

Without memoization, the component re-renders every time the parent renders,
even when its own props are unchanged.

---

#### PERF-003 · Missing useMemo for Expensive Computations · 🟡 MEDIUM
Flag variables assigned via an expensive derivation chain that is NOT wrapped
in `useMemo`:
- `const x = list.filter(...).sort(...)` — NOT inside `useMemo`
- `const x = items.reduce(...)` — NOT inside `useMemo`
- `const x = data.map(...).filter(...)` — NOT inside `useMemo`

These recompute on every render. Flag when the pattern appears in a component
or hook body but is not inside a `useMemo(` call.

**Fix:**
```tsx
const sortedItems = useMemo(
  () => items.slice().sort((a, b) => a.name.localeCompare(b.name)),
  [items]
);
```

---

#### PERF-004 · Missing useCallback for Handler Props · 🟡 MEDIUM
Flag inline or non-memoized function definitions passed as props to components,
specifically when:
- A function is passed as a prop (`onSubmit={handleSubmit}`) but `handleSubmit`
  is defined with `const handleSubmit = (...)` inside the component without `useCallback`.
- The receiving component is wrapped in `React.memo` — the new function reference
  on each render breaks the memo.

**Fix:**
```tsx
const handleDelete = useCallback((id: string) => {
  dispatch(deleteUser(id));
}, [dispatch]);
```

---

#### PERF-005 · Array Index Used as React key · 🟠 HIGH
Flag any `.map(` where the second parameter (index) is used as the `key` prop:
- `.map((item, index) => <Component key={index}`
- `.map((item, i) => <Component key={i}`
- `.map((_ , idx) => <Component key={idx}`

Index keys cause incorrect reconciliation during list reordering, insertion, and deletion.
**Fix:** Use `key={item.id}` or another stable unique identifier.

---

#### PERF-006 · Inline Object or Array Literal in JSX Prop · 🟠 HIGH
Flag JSX expressions where an object or array literal is created directly in props:
- `style={{ ... }}` on a PascalCase component (not a native element)
- `options={[...]}` or `tabs={[...]}` or `columns={[...]}` with literal content
- `config={{ key: value }}` as a prop

These create new references on every render, defeating `React.memo`.
**Fix:** Extract to a constant (static) or `useMemo` (dynamic).

---

#### PERF-007 · Inline Arrow Function as Event Handler Prop · 🟡 MEDIUM
Flag PascalCase component JSX where an event handler prop receives an inline arrow:
- `<Button onClick={() => handleClick(id)} />`
- `<Input onChange={(e) => setValue(e.target.value)} />` (if passed to a memo component)

**Fix:** Wrap the handler in `useCallback` and pass the stable reference.

---

#### PERF-008 · Large List Rendered Without Virtualization · 🟠 HIGH
In any component file over 40 lines that contains a `.map(` producing JSX elements,
flag if none of the following virtualization imports are present:
`react-window`, `react-virtualized`, `FixedSizeList`, `VariableSizeList`,
`AutoSizer`, `@tanstack/react-virtual`.

Note that only **potentially large** lists need virtualization. Flag the pattern
as a medium-confidence finding and recommend the team to verify the list size.

---

#### PERF-009 · Context Value Not Memoized · 🟠 HIGH
Flag any `<SomeContext.Provider value={...}>` where the `value` prop:
- Is an inline object literal: `value={{ theme, setTheme }}`
- Is a computed value not wrapped in `useMemo`

Every non-memoized context value change re-renders all consumers.
**Fix:**
```tsx
const value = useMemo(() => ({ theme, setTheme }), [theme]);
<ThemeContext.Provider value={value}>
```

---

#### PERF-010 · useSelector with Inline Derived Computation · 🟠 HIGH
Flag any `useSelector(` call where the selector function uses `.filter(`, `.map(`,
`.reduce(`, `.find(`, `.sort(`, or `.flatMap(` inline:
```ts
// ❌ Creates new reference every render
const activeUsers = useSelector(state => state.users.filter(u => u.isActive));
```
**Fix:** Use `createSelector` from Redux Toolkit (reselect):
```ts
export const selectActiveUsers = createSelector(
  state => state.users,
  (users) => users.filter(u => u.isActive)
);
```

---

#### PERF-011 · Missing Route-Level Code Splitting · 🟡 MEDIUM
In `App.tsx`, router configuration files (`router.tsx`, `routes.tsx`, `index.tsx`
under a `routes/` or `routing/` directory):
Flag page-level component imports that use static `import` instead of `React.lazy`:
```tsx
// ❌ Loads all pages upfront — increases initial bundle
import DashboardPage from './pages/DashboardPage';

// ✅ Code splits at route level
const DashboardPage = React.lazy(() => import('./pages/DashboardPage'));
```

---

### ══════════════════════════════════════════════════════════════
### [STATE] STATE MANAGEMENT — §5.5 State Management Guidelines
### ══════════════════════════════════════════════════════════════

#### STATE-001 · Legacy Redux: createStore / combineReducers · 🔴 CRITICAL
Flag any:
- `import { createStore } from 'redux'` or `createStore(` call
- `import { combineReducers } from 'redux'` — import direct from `redux` (not RTK)
- Hand-written action creators: `(payload) => ({ type: ACTION_TYPE, payload })`

Legacy Redux is explicitly prohibited by §5.5. Use Redux Toolkit exclusively.

**Fix:**
```ts
import { configureStore } from '@reduxjs/toolkit';
export const store = configureStore({ reducer: { users: userReducer } });
```

---

#### STATE-002 · Manual Server State in useState + useEffect · 🔴 CRITICAL
Flag any component or hook that combines ALL THREE of:
1. `useState(null)`, `useState([])`, or `useState({})` for data
2. `useEffect(` that triggers a data fetch
3. `axios`, `fetch`, or `httpClient` call inside the effect

This pattern is explicitly prohibited by §5.5. Server state must be managed
by RTK Query or TanStack Query.

**Fix:**
```tsx
// ✅ Replace the entire useState + useEffect + axios block with:
const { data: users, isLoading, isError } = useGetUsersQuery();
```

---

#### STATE-003 · Manual Loading / Error State · 🟠 HIGH
Flag `useState(false)` or `useState(true)` used as a loading flag in the same
component or hook that also makes an HTTP call. RTK Query provides `isLoading`,
`isFetching`, and `isError` automatically — manual state management is redundant
and inconsistent.

---

#### STATE-004 · Unmemoized Derived Selector · 🟠 HIGH
Flag `useSelector(state => state.<slice>.<field>.filter/map/reduce/sort/find(...))`.
Inline derivations inside `useSelector` create a new reference on every store update,
causing all consuming components to re-render unnecessarily.

**Fix:** Use `createSelector`:
```ts
export const selectActiveUsers = createSelector(
  (state: RootState) => state.users.list,
  (users) => users.filter(u => u.isActive)
);
```

---

#### STATE-005 · Server State Stored in Redux Slice · 🟠 HIGH
Flag slice files (`*Slice.ts`) that use `createAsyncThunk` or `builder.addCase`
with `.fulfilled` / `.pending` / `.rejected` to manually cache API responses —
unless the file also uses `createApi` / `fetchBaseQuery` (RTK Query).

Manual async thunk patterns for server data are superseded by RTK Query, which
handles caching, invalidation, and loading/error states automatically.

---

#### STATE-006 · UI State Elevated to Global Store · 🟡 MEDIUM
Flag Redux slices or Zustand stores that contain fields clearly representing
local UI state rather than shared domain state:
- `isModalOpen`, `isDrawerOpen`, `isSidebarCollapsed`
- `activeTab`, `selectedFilter`, `searchQuery`

These fields belong in local `useState` — not in the global store.
Elevating them to global state increases coupling and re-render surface area.

---

#### STATE-007 · State Types Mixed — UI / Server / Domain Conflation · 🟡 MEDIUM
Flag Redux slices that mix all three state categories in one slice without
separation:
- UI state (modal open, filter, tab selection)
- Server state (fetched list of items, pagination metadata)
- Domain state (business entity — selected item, computed summary)

§5.5 requires these three to be kept clearly separate. Server state must
move to RTK Query; UI state must move to local component state.

---

#### STATE-008 · Zustand / RTK Used Without Proper State Category Separation · 🟡 MEDIUM
In Zustand stores: flag if the store mixes API response data (server state)
with UI toggle state in the same `create(...)` call without clear separation.

In RTK Query API slices: flag if the `transformResponse` function is absent
where DTO-to-domain mapping would be required (raw API shape exposed to components).

---

#### STATE-009 · Store Not Organised by Feature / Domain · 🟡 MEDIUM
If the project has a `src/store/` directory, flag if it lacks sub-organisation:
- All slices directly in `src/store/` with no feature grouping
- No `src/store/api/` directory for RTK Query API slices
- No `src/store/slices/` for domain slices

Expected minimum structure:
```
src/store/
├── index.ts            ← configureStore
├── api/                ← RTK Query API slices
└── slices/             ← domain state slices
```

---

### ══════════════════════════════════════════════════════════════
### [ERR] ERROR HANDLING — §5.7 Error Handling Standards
### ══════════════════════════════════════════════════════════════

#### ERR-001 · Missing Root-Level Error Boundary · 🔴 CRITICAL
In `App.tsx`, `main.tsx`, or `index.tsx`: flag if there is no `ErrorBoundary`
wrapping the root component tree. Look for imports from `react-error-boundary`,
a class component extending `React.Component` with `componentDidCatch`,
or any `ErrorBoundary` component wrapping `<Router>` or `<App>`.

Without a root Error Boundary, any unhandled render error crashes the entire application.

**Fix:**
```tsx
import { ErrorBoundary } from 'react-error-boundary';
<ErrorBoundary FallbackComponent={ErrorFallback} onError={logError}>
  <App />
</ErrorBoundary>
```

---

#### ERR-002 · Missing Feature-Level Error Boundaries · 🟠 HIGH
In page components and dashboard/widget containers: flag if data-heavy components
(`RevenueChart`, `UserTable`, `ActivityFeed`, `DataGrid`) are rendered without
a surrounding `ErrorBoundary`. Feature-level boundaries isolate failures to
individual widgets and prevent cascade crashes.

---

#### ERR-003 · Async / Event Handler Errors Without try/catch · 🟠 HIGH
Flag `async` functions and event handlers that:
- Make API calls (`axios`, `fetch`, `httpClient`) without a wrapping `try/catch`
- Use `.then(` without a corresponding `.catch(`
- Use `await` expressions not inside a `try` block

Unhandled promise rejections are not caught by Error Boundaries.

**Fix:**
```tsx
const handleSubmit = async () => {
  try {
    await submitForm(formData);
    showSuccessToast('Submitted.');
  } catch (error) {
    logError(error);
    showErrorToast('Submission failed. Please retry.');
  }
};
```

---

#### ERR-004 · Raw Error Object Rendered in UI · 🔴 CRITICAL
Flag any JSX or template expression that renders error internals directly:
- `{error.message}` in JSX when `error` is a caught exception (not a normalized ApiError)
- `{error.stack}` in JSX
- `<pre>{JSON.stringify(error)}</pre>` or similar
- `setErrorMessage(error.message)` where the message is then rendered without sanitization

Internal error details (stack traces, SQL errors, internal codes) must never be
shown to users. Only normalized, human-readable messages should be displayed.

---

#### ERR-005 · API Errors Not Normalized · 🟠 HIGH
Flag components or hooks that catch API errors and consume them without normalizing:
- `catch (error) { setError(error) }` where `error` is an Axios/fetch error object
- `catch (error as AxiosError) { setMessage(error.response.data.message) }`
  — directly accessing the raw API response shape

§5.7 requires a centralized error normalization layer in the service/interceptor:
```ts
// All errors must be normalized to ApiError shape before reaching components
interface ApiError { status: number; code: string; message: string; field?: string; }
```

---

#### ERR-006 · No Centralized Error Logging · 🟠 HIGH
Flag components, hooks, and services that:
- Use only `console.error(error)` without calling a centralized logger
- Have `catch` blocks with no error reporting at all (empty catch or just `setError`)
- Do not import from a logger utility (`logError`, `logger`, `Sentry`, `@sentry/react`)

§5.7 requires all errors to be sent to a monitoring tool (Sentry, Datadog, etc.).

**Fix:**
```ts
// utils/logger.ts
import * as Sentry from '@sentry/react';
export function logError(error: unknown, context?: Record<string, unknown>): void {
  if (import.meta.env.DEV) console.error('[Error]', error, context);
  Sentry.captureException(error, { extra: context });
}
```

---

#### ERR-007 · User-Facing Error Message Without Recovery Action · 🟡 MEDIUM
Flag error display patterns that show a message but offer NO recovery mechanism:
- A static `<p>Something went wrong.</p>` with no retry button, redirect, or contact link
- An error alert that auto-dismisses without giving the user a path forward
- An error state that renders an empty div or null without explanation

§5.7 requires every error to include a recovery action (retry, back, contact support).

---

#### ERR-008 · Empty or Silent catch Blocks · 🟠 HIGH
Flag `catch` blocks that contain only:
- `catch (error) {}` — completely silent
- `catch (error) { return; }` — swallows the error
- `catch { /* TODO */ }` — unaddressed

Silent failures make debugging impossible and hide real errors from monitoring.

---

#### ERR-009 · Error Boundary Missing onError Prop · 🟡 MEDIUM
Flag `<ErrorBoundary>` usage (from `react-error-boundary` or custom) that does not
include an `onError` prop wired to the centralized error logger.

Without `onError`, render errors are caught visually but are never sent to monitoring.

---

#### ERR-010 · Inconsistent Error Message Format Across Components · 🟡 MEDIUM
Flag components where error messages are presented differently:
- Some use `<Alert severity="error">`, others use `<p className="error-text">`,
  others use `toast.error(...)` — no consistent pattern.
- Raw API error codes shown in one place and human-readable messages in another.

§5.7 requires consistent UI patterns:
| Error Type | UI Pattern |
|---|---|
| Form validation | Inline below field |
| Non-fatal API error | Toast notification |
| Auth / session expiry | Redirect to login |
| Fatal / unknown | Full-page fallback |

---

## PHASE 4 — GENERATE THE REVIEW REPORT

After reading and analysing all files, use the **Edit** tool to create (or overwrite)
`coding-practices-review-report.md` at the project root.

Then produce a concise chat summary (max 30 lines) after the file is written.

The report must use the structure below verbatim:

---

```markdown
# React Coding Practices Review Report
## Principles Reviewed: [Security | Performance | State Mgmt | Error Handling | All]
## Skill Files Referenced: [list which were found and read]
## Based on: React Coding Standards §5.2, §5.3, §5.5, §5.7

---

## 📊 EXECUTIVE SUMMARY

| Metric | Value |
|---|---|
| Files Reviewed | [N] |
| 🔴 Critical Issues | [N] |
| 🟠 High Priority Issues | [N] |
| 🟡 Medium Priority Issues | [N] |
| 🔵 Low Priority / Best Practice | [N] |
| Total Findings | [N] |
| ✅ Compliant Patterns Identified | [N] |

### Domain Scorecard

| Domain | Skill File | Critical | High | Medium | Status |
|---|---|---|---|---|---|
| Security | react-security.md | [N] | [N] | [N] | 🔴 / 🟠 / ✅ |
| Performance | react-performance.md | [N] | [N] | [N] | 🔴 / 🟠 / ✅ |
| State Management | react-state-mgmt.md | [N] | [N] | [N] | 🔴 / 🟠 / ✅ |
| Error Handling | react-error-handling.md | [N] | [N] | [N] | 🔴 / 🟠 / ✅ |

> Domain Status: 🔴 Critical violations present · 🟠 High issues present · ✅ No blocking issues

---

## 🔴 CRITICAL — Fix Immediately

### [CHECK-ID] [Domain] — [Short Title]

**File:** `src/path/to/file.tsx`  **Line:** ~[N]
**Check:** [e.g., SEC-001 — Hardcoded Credentials]
**Skill File:** react-security.md §5.2

**Issue:**
> [Precise description of what was found]

**Violating Code:**
\`\`\`tsx
[exact or paraphrased code showing the problem]
\`\`\`

**Required Fix:**
\`\`\`tsx
[concrete corrected code — must be copy-paste usable]
\`\`\`

**Risk / Impact:** [What can go wrong if this is not fixed]

---

[Repeat for every CRITICAL finding]

---

## 🟠 HIGH PRIORITY — Fix Before Merge

[Same block format as CRITICAL — check ID, file, line, code, fix, impact]

---

## 🟡 MEDIUM PRIORITY — Fix This Sprint

[Same block format — abbreviated where appropriate]

---

## 🔵 LOW PRIORITY — Best Practice Improvements

[Compact list format: File · Check · One-line description]
- `src/...` · PERF-002 · Add React.memo to UserCard — exported component in components/ receives props

---

## ✅ COMPLIANT PATTERNS — Recognised Good Practices

[Table of patterns in the codebase that correctly implement the reviewed standards]

| Pattern | File | Domain | Why It's Correct |
|---|---|---|---|
| RTK Query for server state | `src/store/api/userApi.ts` | State Mgmt | Correctly uses builder.query — no manual state |
| Error Boundary at app root | `src/App.tsx` | Error Handling | ErrorBoundary wraps Router with onError logger |
| createSelector for derived data | `src/store/selectors/userSelectors.ts` | Performance | Memoized selector prevents unnecessary re-renders |
| ... | | | |

---

## 📁 FILE-BY-FILE REVIEW SUMMARY

| File | Critical | High | Medium | Notes |
|---|---|---|---|---|
| `src/components/LoginForm.tsx` | 2 | 1 | 0 | SEC-001 hardcoded key; SEC-004 localStorage token |
| `src/pages/DashboardPage.tsx` | 0 | 2 | 1 | PERF-001 lazy+no-Suspense; ERR-002 no widget boundary |
| ... | | | | |

Files with zero findings are not listed in this table.

---

## 🛠 REMEDIATION GUIDE — Copy-Paste Code Fixes

For each domain with findings, provide targeted, working code examples:

### Security

#### Replacing Hardcoded Credentials
\`\`\`ts
// ❌ Current — hardcoded, commits to git
const API_KEY = 'sk-abcdefghijklmnop123456';

// ✅ Fix — environment variable reference
const API_KEY = import.meta.env.VITE_API_KEY;
// Add to .env (gitignored): VITE_API_KEY=your-actual-key
// Add to .env.example: VITE_API_KEY=
\`\`\`

#### Safe HTML Rendering
\`\`\`tsx
import DOMPurify from 'dompurify';
<div dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(content) }} />
\`\`\`

### Performance

#### Extracting Data Logic to a Custom Hook (SRP + Performance)
\`\`\`tsx
// ❌ Mixed concerns in one component
function UserList() {
  const [users, setUsers] = useState([]);
  useEffect(() => { axios.get('/api/users').then(r => setUsers(r.data)); }, []);
  return <>{users.map(u => <UserCard key={u.id} user={u} />)}</>;
}

// ✅ Concerns separated; RTK Query handles state
const { data: users } = useGetUsersQuery();
function UserList() {
  const { data: users } = useGetUsersQuery();
  return <>{users?.map(u => <UserCard key={u.id} name={u.name} avatarUrl={u.avatarUrl} />)}</>;
}
\`\`\`

### State Management

#### Migrating from Manual Fetch to RTK Query
\`\`\`ts
// src/store/api/userApi.ts
import { createApi, fetchBaseQuery } from '@reduxjs/toolkit/query/react';
export const userApi = createApi({
  reducerPath: 'userApi',
  baseQuery: fetchBaseQuery({ baseUrl: import.meta.env.VITE_API_BASE_URL }),
  tagTypes: ['User'],
  endpoints: (builder) => ({
    getUsers: builder.query<User[], void>({ query: () => '/users', providesTags: ['User'] }),
  }),
});
export const { useGetUsersQuery } = userApi;
\`\`\`

### Error Handling

#### Complete Error Boundary Setup
\`\`\`tsx
// src/utils/logger.ts
import * as Sentry from '@sentry/react';
export const logError = (error: unknown, ctx?: Record<string, unknown>) => {
  if (import.meta.env.DEV) console.error(error, ctx);
  Sentry.captureException(error, { extra: ctx });
};

// src/App.tsx
import { ErrorBoundary } from 'react-error-boundary';
import { logError } from './utils/logger';
function ErrorFallback({ error, resetErrorBoundary }) {
  return (
    <div role="alert">
      <p>Something went wrong. Please try again.</p>
      <button onClick={resetErrorBoundary}>Retry</button>
    </div>
  );
}
export function App() {
  return (
    <ErrorBoundary FallbackComponent={ErrorFallback} onError={logError}>
      <Router><Routes /></Router>
    </ErrorBoundary>
  );
}
\`\`\`

---

## 📋 DOMAIN CHECKLISTS — Post-Remediation Verification

### Security Checklist (§5.2)
- [ ] No hardcoded API keys, passwords, or secrets in source code
- [ ] `.env` files added to `.gitignore`; `.env.example` maintained with placeholders
- [ ] All APIs called over HTTPS
- [ ] Auth tokens stored in HTTP-only cookies, not localStorage
- [ ] `dangerouslySetInnerHTML` uses DOMPurify.sanitize()
- [ ] `eval()` removed — replaced with safe alternatives
- [ ] User input validated with Zod or Yup before API calls
- [ ] RBAC enforced on protected routes (role checked, not just auth state)
- [ ] `npm audit` run — zero high/critical vulnerabilities

### Performance Checklist (§5.3)
- [ ] Route-level code splitting with React.lazy + Suspense
- [ ] React.memo applied to exported components in components/
- [ ] useMemo wraps expensive filter/sort/reduce chains
- [ ] useCallback wraps handlers passed to memoized children
- [ ] No array index used as React key
- [ ] No inline object/array literals in JSX props
- [ ] Large lists use react-window virtualization
- [ ] Context values wrapped in useMemo
- [ ] Redux selectors use createSelector for derived data

### State Management Checklist (§5.5)
- [ ] No legacy Redux (createStore, combineReducers) in codebase
- [ ] Server state managed by RTK Query or TanStack Query
- [ ] No useState + useEffect + axios pattern for data fetching
- [ ] No manual loading/error useState flags alongside API calls
- [ ] useSelector computed data uses createSelector
- [ ] UI state kept local (not elevated to global store without reason)
- [ ] Redux store organized: store/index.ts, store/api/, store/slices/

### Error Handling Checklist (§5.7)
- [ ] Root-level ErrorBoundary in App.tsx with onError logger
- [ ] Feature-level ErrorBoundaries around critical data widgets
- [ ] Async handlers have try/catch — no unhandled promise rejections
- [ ] API errors normalized to ApiError shape in service/interceptor layer
- [ ] No raw error objects (.message, .stack) rendered in UI
- [ ] Centralized error logger (Sentry or equivalent) called in all catch blocks
- [ ] Every error UI includes a recovery action (retry, redirect, contact)
- [ ] No empty or silent catch blocks

---

## 📈 PRIORITISED REMEDIATION PLAN

### Immediate (before next commit)
[List all CRITICAL findings as discrete tasks]

| # | File | Finding | Check | Effort |
|---|---|---|---|---|
| 1 | `src/services/api.ts` | Hardcoded Stripe API key | SEC-001 | Low |
| 2 | `src/App.tsx` | No root Error Boundary | ERR-001 | Low |
| ... | | | | |

**Effort:** Low (< 30 min) · Medium (30 min – 2 hrs) · High (> 2 hrs)

### Before Merge
[All HIGH findings as tasks]

### This Sprint
[All MEDIUM findings as tasks]
```

---

## PHASE 5 — CHAT SUMMARY

After writing the report file, produce a concise summary in the chat:

1. Confirm `coding-practices-review-report.md` was written to the project root.
2. State the total critical / high / medium finding counts.
3. Show the domain scorecard (one line per domain: status + finding counts).
4. List the top 3 most critical findings (check ID, file, one-line description).
5. State which domain has the most issues.
6. Call out any domain with zero findings (positive recognition).
7. Point to the report file for full remediation details and copy-paste fixes.

Keep the summary under 35 lines. All detail is in the generated report file.

---

## EXECUTION NOTES

- Read ALL files before writing the report or producing chat output.
- The report is written with the Edit tool; the summary is the chat response.
- Security findings (SEC-*) default to CRITICAL unless explicitly noted HIGH/MEDIUM above.
- Do not report false positives. Mark ambiguous cases as MEDIUM with a note to verify manually.
- Findings that span multiple files must be grouped under one check ID with a table
  of all affected files rather than repeated individual entries.
- Code examples in the report must be concrete, working, and copy-paste ready.
- The domain scorecard status is: 🔴 if ANY Critical in that domain; 🟠 if ANY High
  but no Critical; ✅ if only Medium/Low or zero findings.
- Call out the skill files that were successfully read at the top of the report.
