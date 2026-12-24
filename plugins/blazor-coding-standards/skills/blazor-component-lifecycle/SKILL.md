---
name: blazor-component-lifecycle
description: Cognine's Blazor component lifecycle rules - SetParametersAsync, OnInitialized(Async) for one-time setup and initial data load, OnParametersSet(Async) to reload when a route or input parameter changes (compare with the previous value), OnAfterRender(Async) with firstRender only for JS interop and focus once the DOM exists, ShouldRender to skip re-renders, and Dispose/DisposeAsync (with @implements IDisposable or IAsyncDisposable) to unsubscribe events, cancel timers and dispose JS references to avoid circuit memory leaks. Includes loading/error state handling in load methods. Use whenever writing or reviewing lifecycle methods, data loading, event subscriptions, timers, or disposal in a Blazor component. Complements the lifecycle hook that blocks undisposed subscriptions and JS references, missing IDisposable, and JS interop before first render.
---

# Cognine Blazor — Component Lifecycle

Lifecycle methods fire in a fixed order and serve distinct purposes — **using the wrong method
causes subtle bugs**. A companion hook (`hooks/scripts/check_component_lifecycle.py`) blocks the
mechanical mistakes marked 🚫 below.

## Order and purpose

| Method | When it fires | Use for |
|---|---|---|
| `SetParametersAsync` | Before first render and on every parent re-render | Advanced: intercept parameters before they are set |
| `OnInitialized` / `Async` | **Once**, when the component first mounts | One-time setup: load initial data, subscribe to events |
| `OnParametersSet` / `Async` | After **every** parameter change from the parent | Reload data when a route parameter or input changes |
| `OnAfterRender` / `Async` | After every render completes | JS interop (DOM is ready), focus management |
| `ShouldRender` | Before every re-render (except the first) | Prevent unnecessary re-renders for performance |
| `Dispose` / `DisposeAsync` | When the component is removed from the DOM | Unsubscribe from events, cancel timers, dispose resources |

**The most important rule:** load initial data in `OnInitializedAsync`; reload when a parameter
changes in `OnParametersSetAsync`; use `OnAfterRenderAsync(firstRender: true)` **only** for
JavaScript interop that needs the DOM.

## Reference component

```razor
@implements IAsyncDisposable
@code {
    /// <summary>The employee to display; reloads when it changes.</summary>
    [Parameter] public int EmployeeId { get; set; }

    private EmployeeDto?  _employee;
    private bool          _isLoading = true;
    private string?       _errorMessage;
    private int           _previousEmployeeId;
    private IJSObjectReference? _jsModule;

    // 1. FIRST RENDER — load initial data
    protected override async Task OnInitializedAsync()
    {
        _previousEmployeeId = EmployeeId;
        await LoadEmployeeAsync();
    }

    // 2. PARAMETER CHANGES — reload when EmployeeId changes (e.g. user navigates
    //    from /employees/1 to /employees/2 without the component being destroyed)
    protected override async Task OnParametersSetAsync()
    {
        if (EmployeeId != _previousEmployeeId)
        {
            _previousEmployeeId = EmployeeId;
            await LoadEmployeeAsync();
        }
    }

    // 3. AFTER RENDER — JS interop is only safe after the DOM is ready
    protected override async Task OnAfterRenderAsync(bool firstRender)
    {
        if (firstRender)
            _jsModule = await JS.InvokeAsync<IJSObjectReference>(
                "import", "./js/employeeInterop.js");
    }

    // 4. DISPOSE — always clean up async resources
    public async ValueTask DisposeAsync()
    {
        if (_jsModule is not null)
            await _jsModule.DisposeAsync();
    }

    private async Task LoadEmployeeAsync()
    {
        _isLoading = true;
        _errorMessage = null;
        try
        {
            _employee = await EmployeeService.GetByIdAsync(EmployeeId);
        }
        catch (Exception ex)
        {
            Logger.LogError(ex, "Failed to load employee {Id}", EmployeeId);
            _errorMessage = "Could not load employee details. Please try again.";
        }
        finally { _isLoading = false; }
    }
}
```

## Rules

- 🚫 **No JS interop in `OnInitialized(Async)` or `OnParametersSet(Async)`** — the DOM doesn't
  exist yet (and during prerendering there is no JS runtime). Use
  `OnAfterRenderAsync(firstRender)`.
- Always guard parameter-driven reloads by comparing with the previous value — otherwise every
  parent re-render reloads data.
- 🚫 **Every subscription has a matching unsubscribe** (`+=` needs `-=` in `Dispose`). In Blazor
  Server an un-unsubscribed component stays alive for the whole circuit — a memory leak.
- 🚫 **A component that defines `Dispose` / `DisposeAsync` must declare
  `@implements IDisposable` / `@implements IAsyncDisposable`** (or the interface on the
  code-behind class) — otherwise Blazor never calls it.
- 🚫 **Every `IJSObjectReference` is disposed** in `DisposeAsync`, and every
  `DotNetObjectReference` is disposed (`_dotNetRef?.Dispose()`) — see `blazor-js-interop`.
- Timers (`System.Threading.Timer`, `PeriodicTimer`) and `CancellationTokenSource`s are disposed /
  cancelled in `Dispose`.
- Data-loading methods set loading/error state explicitly (see `blazor-error-handling`).

## Review checklist

- [ ] Initial load in `OnInitializedAsync`; parameter-driven reload in `OnParametersSetAsync` with a
      changed-value guard.
- [ ] JS interop only in `OnAfterRenderAsync(firstRender)`.
- [ ] Every `+=` has a `-=`; `Dispose`/`DisposeAsync` declared via `@implements`.
- [ ] JS module and `DotNetObjectReference` disposed; timers stopped.
