---
name: react-error-handling
description: >
  Apply this skill whenever working on React.js projects that require guidance on error
  handling strategy. Use this when a user asks about implementing Error Boundaries,
  normalizing API error responses, displaying user-friendly error messages, logging
  errors to monitoring tools like Sentry, or preventing internal errors from leaking to
  the UI. Also trigger when reviewing React code for missing error boundaries, unhandled
  promise rejections, raw error objects rendered in the UI, or absent error logging.
  Trigger when a user asks "how should I handle errors in React" or "where do I catch
  API errors".
---

# React Error Handling Standards

Covers: Global error boundaries, API error normalization, user-facing error messages,
error logging, and preventing internal error leakage — mapped to section 5.7 of the
React Coding Standards.

---

## 5.7 Error Handling Standards

Robust error handling protects both the user experience and system integrity. Errors must
be caught at the right layer, presented in a user-friendly way, logged for observability,
and never leaked as raw technical detail into the UI.

---

### Global Error Boundaries

**Error Boundaries** are React class components (or wrappers from `react-error-boundary`)
that catch JavaScript errors in their child component tree and render a fallback UI
instead of crashing the whole page.

**Rules:**
- **Every application must have at least one root-level Error Boundary** wrapping the
  entire component tree
- Place additional Error Boundaries around **critical feature subtrees** (dashboards,
  data-heavy widgets, third-party embedded components) to isolate failures
- Error Boundaries only catch **render-phase errors** — they do not catch errors inside
  event handlers or async code; handle those separately (see below)

```tsx
// Recommended: use react-error-boundary for a simpler API
import { ErrorBoundary } from 'react-error-boundary';

function ErrorFallback({ error, resetErrorBoundary }: FallbackProps) {
  return (
    <div role="alert">
      <h2>Something went wrong.</h2>
      <p>Please try again or contact support if the problem persists.</p>
      <button onClick={resetErrorBoundary}>Try again</button>
    </div>
  );
}

// Root-level boundary
function App() {
  return (
    <ErrorBoundary FallbackComponent={ErrorFallback} onError={logErrorToSentry}>
      <Router>
        <Routes />
      </Router>
    </ErrorBoundary>
  );
}

// Feature-level boundary — isolates a widget from crashing the page
function DashboardPage() {
  return (
    <main>
      <ErrorBoundary FallbackComponent={WidgetErrorFallback}>
        <RevenueChart />
      </ErrorBoundary>
      <ErrorBoundary FallbackComponent={WidgetErrorFallback}>
        <UserActivityTable />
      </ErrorBoundary>
    </main>
  );
}
```

---

### Event Handler & Async Error Handling

Error Boundaries do **not** catch errors thrown inside event handlers or `async`
functions. Handle these explicitly:

```tsx
// ✅ Async error handling in event handler
async function handleSubmit() {
  try {
    await submitForm(formData);
    showSuccessToast('Form submitted successfully.');
  } catch (error) {
    logError(error);
    showErrorToast('Submission failed. Please try again.');
  }
}

// ✅ Unhandled promise rejection — add a global listener as a safety net
window.addEventListener('unhandledrejection', (event) => {
  logError(event.reason);
});
```

---

### Normalizing API Error Responses

API errors must be normalized into a consistent shape before they reach components.
Components must never inspect raw Axios or fetch error objects directly.

**Define a standard error shape:**

```ts
// types/ApiError.ts
export interface ApiError {
  status: number;       // HTTP status code
  code: string;         // Machine-readable error code (e.g. 'USER_NOT_FOUND')
  message: string;      // Human-readable description
  field?: string;       // Optional: field-level validation error
}
```

**Normalize in the service layer:**

```ts
// services/httpClient.ts
import axios, { AxiosError } from 'axios';
import type { ApiError } from '../types/ApiError';

function normalizeError(error: AxiosError): ApiError {
  const data = error.response?.data as Record<string, unknown> | undefined;
  return {
    status:  error.response?.status ?? 0,
    code:    (data?.code as string)    ?? 'UNKNOWN_ERROR',
    message: (data?.message as string) ?? 'An unexpected error occurred.',
    field:   data?.field as string | undefined,
  };
}

export const httpClient = axios.create({ baseURL: '/api' });

httpClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => Promise.reject(normalizeError(error))
);
```

**Consume in components via RTK Query error typing — never inspect raw errors:**

```tsx
const { data, error, isError } = useGetUserQuery(userId);

if (isError && error) {
  const apiError = error as ApiError;
  // Use apiError.message — never render the raw error object
}
```

---

### User-Friendly Error Messages

- **Always show human-readable messages** — never render raw error objects, stack traces,
  or technical codes in the UI
- **Be specific where possible** — "Invalid email address" is better than "Validation error"
- **Offer a recovery action** — a retry button, a redirect, or support contact
- **Use consistent UI patterns** — toast notifications for transient errors, inline
  messages for form validation, full-page fallbacks for fatal errors

```tsx
// ❌ Exposes internal detail to the user
<p>{error.message}</p>   // e.g. "AxiosError: Request failed with status code 403"

// ✅ User-friendly, actionable
{isError && (
  <Alert severity="error" action={<Button onClick={refetch}>Retry</Button>}>
    Failed to load user data. Please try again.
  </Alert>
)}
```

**Error message hierarchy:**

| Error Type | UI Pattern | Example Message |
|---|---|---|
| Form validation | Inline below field | "Email address is required." |
| Non-fatal API error | Toast notification | "Could not save changes. Please retry." |
| Authentication error | Redirect to login | — |
| Fatal / unknown error | Full-page fallback | "Something went wrong. Our team has been notified." |
| Not found (404) | Dedicated 404 page | "The page you're looking for doesn't exist." |

---

### Error Logging

All errors must be logged to a centralized monitoring tool (e.g., Sentry, Datadog,
New Relic). Do not rely on `console.error` alone in production.

```ts
// utils/logger.ts
import * as Sentry from '@sentry/react';

export function logError(error: unknown, context?: Record<string, unknown>): void {
  // Always log to console in development
  if (import.meta.env.DEV) {
    console.error('[Error]', error, context);
  }
  // Always report to Sentry in production
  Sentry.captureException(error, { extra: context });
}
```

**Integrate with Error Boundary:**

```tsx
import { ErrorBoundary } from 'react-error-boundary';
import { logError } from '../utils/logger';

<ErrorBoundary
  FallbackComponent={ErrorFallback}
  onError={(error, info) => logError(error, { componentStack: info.componentStack })}
>
  <App />
</ErrorBoundary>
```

**Log contextual data** — include user ID, route, feature name, and relevant request
metadata (without PII) so errors are actionable in the monitoring dashboard.

---

### Preventing Internal Error Exposure

- **Never expose stack traces, SQL errors, or internal service messages** to the UI
- **Backend error messages must be sanitized** before reaching the frontend — the API
  should return normalized error responses (status + code + message), not raw exceptions
- **Catch-all fallbacks** must show a generic message — "Something went wrong" is
  correct; `error.stack` in a `<pre>` tag is not

```tsx
// ❌ Leaks internal error to the UI
catch (error) {
  setError((error as Error).stack); // Never render this
}

// ✅ Safe fallback — internal detail goes to the logger, not the UI
catch (error) {
  logError(error);
  setErrorMessage('An unexpected error occurred. Please try again.');
}
```

---

### Error Handling Checklist (per PR)

| Check | Status |
|---|---|
| Root-level Error Boundary wraps the full component tree | ☐ |
| Feature-level Error Boundaries isolate critical widgets | ☐ |
| Async/event handler errors caught in `try/catch` | ☐ |
| API errors normalized to a consistent shape in the service layer | ☐ |
| User-facing messages are human-readable and offer a recovery action | ☐ |
| Raw error objects, stack traces, and codes never rendered in UI | ☐ |
| All errors logged to the centralized monitoring tool (Sentry, etc.) | ☐ |
| Internal errors not exposed to the browser console in production | ☐ |
