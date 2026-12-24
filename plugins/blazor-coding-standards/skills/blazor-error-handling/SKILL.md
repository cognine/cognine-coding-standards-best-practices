---
name: blazor-error-handling
description: Cognine's Blazor error handling standards - a top-level ErrorBoundary around the RouteView plus fine-grained ErrorBoundary around independent widgets so one failure does not break the page, ErrorContent that never shows exception messages or stack traces to users, and explicit handling of all three async data states (loading, empty, error with retry) in every data-loading component, with errors logged via ILogger and a friendly message shown. Use whenever writing a component that loads data, wrapping sections in ErrorBoundary, writing catch blocks in components, or reviewing error UX in a Blazor app. Complements the security hook that blocks exception details rendered to users.
---

# Cognine Blazor — Error Handling

A companion hook (`hooks/scripts/check_blazor_security.py`) blocks exception details
(`.Message`, `.StackTrace`, `.ToString()`) rendered inside `ErrorContent`, and `ex.Message` from a
generic `catch (Exception ex)` assigned to UI state.

## ErrorBoundary — catching component errors

Without an `ErrorBoundary`, one component throwing an unhandled exception **crashes the entire
page** (and in Blazor Server can terminate the circuit). Wrap sections of **independent
functionality** in their own `ErrorBoundary`.

```razor
@* App.razor / Routes.razor or MainLayout — top-level error boundary catches everything *@
<Router AppAssembly="@typeof(App).Assembly">
    <Found Context="routeData">
        <ErrorBoundary>
            <ChildContent>
                <RouteView RouteData="@routeData" DefaultLayout="@typeof(MainLayout)" />
            </ChildContent>
            <ErrorContent Context="ex">
                <div class="alert alert-danger">
                    <h4>Something went wrong</h4>
                    <p>An unexpected error occurred. Please refresh the page.</p>
                    @* Never show ex.Message or ex.StackTrace to end users in production *@
                </div>
            </ErrorContent>
        </ErrorBoundary>
    </Found>
</Router>
```

```razor
@* Fine-grained — isolate a widget so its failure does not break the whole page *@
<div class="row">
    <div class="col-8">
        <EmployeeList />   @* Main content *@
    </div>
    <div class="col-4">
        <ErrorBoundary>   @* Sidebar widget isolated — can fail independently *@
            <ChildContent>
                <UpcomingBirthdays />
            </ChildContent>
            <ErrorContent>
                <p class="text-muted">Upcoming birthdays unavailable.</p>
            </ErrorContent>
        </ErrorBoundary>
    </div>
</div>
```

- 🚫 **Never** render `ex.Message`, `ex.StackTrace`, or `ex.ToString()` in `ErrorContent`.
- Unhandled exceptions caught by an `ErrorBoundary` are logged by the framework; for a page-level
  boundary that should recover after navigation, keep a reference (`@ref="_errorBoundary"`) and
  call `_errorBoundary?.Recover()` in `OnParametersSet`.
- `ErrorBoundary` does **not** catch exceptions in event handlers you `await` and handle yourself,
  nor errors outside rendering/lifecycle — handle those explicitly (next section).

## Handling loading, empty, and error states

Every component that loads data asynchronously must explicitly handle **three states: loading,
empty (loaded but no data), and error**. Components that only handle the happy path produce blank
screens or endless spinners.

```razor
@* ✅ CORRECT — all three states handled explicitly *@
@if (_isLoading)
{
    <LoadingSpinner Message="Loading employees..." />
}
else if (_errorMessage is not null)
{
    <div class="alert alert-danger">
        <strong>Error:</strong> @_errorMessage
        <button class="btn btn-sm btn-outline-danger ms-2" @onclick="LoadAsync">
            Retry
        </button>
    </div>
}
else if (!_employees.Any())
{
    <div class="alert alert-info">
        No employees found. <a href="/employees/create">Add the first one.</a>
    </div>
}
else
{
    @foreach (var emp in _employees)
    {
        <EmployeeCard @key="emp.EmployeeId" Employee="emp" />
    }
}
```

The load method sets the states and logs failures:

```csharp
private async Task LoadAsync()
{
    _isLoading = true;
    _errorMessage = null;
    try
    {
        _employees = await EmployeeService.GetAllAsync();
    }
    catch (Exception ex)
    {
        Logger.LogError(ex, "Failed to load employees");
        _errorMessage = "Could not load employees. Please try again.";   // friendly, not ex.Message
    }
    finally { _isLoading = false; }
}
```

- Start with `_isLoading = true` so the first render shows the spinner, not an empty state.
- Always offer a **Retry** for recoverable errors.
- Log with structured placeholders (`{Id}`), never string interpolation.

## Review checklist

- [ ] Top-level `ErrorBoundary` around the route view; independent widgets isolated.
- [ ] No exception text in `ErrorContent` or UI messages.
- [ ] Every data-loading component handles loading, empty and error (with retry).
