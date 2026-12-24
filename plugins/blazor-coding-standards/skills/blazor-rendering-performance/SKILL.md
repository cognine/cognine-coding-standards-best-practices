---
name: blazor-rendering-performance
description: Cognine's Blazor rendering performance rules - override ShouldRender in leaf or expensive components (and list items) to skip re-renders when their data has not changed, call StateHasChanged manually only for timer, background-thread or SignalR hub callbacks and always via InvokeAsync(StateHasChanged) there (never redundantly in normal event handlers or lifecycle methods), and use the Virtualize component (Items, or ItemsProvider with CancellationToken for server-side paging, ItemSize, OverscanCount, Placeholder) for large lists. Use whenever a component re-renders too often, a list is large, or code calls StateHasChanged, uses timers or hub callbacks in a Blazor component. Complements the lifecycle hook that blocks StateHasChanged from timer or hub callbacks without InvokeAsync.
---

# Cognine Blazor — Rendering Performance

## ShouldRender — controlling re-render frequency

By default a component re-renders whenever its **parent** re-renders, even if none of its
parameters changed. Override `ShouldRender` in leaf components that display static data,
computationally expensive components, and **components rendered many times in lists**.

```csharp
// EmployeeCard.razor.cs — only re-render when the employee data actually changes
public partial class EmployeeCard
{
    private int? _previousEmployeeId;

    protected override bool ShouldRender()
    {
        // Re-render if EmployeeId changed (new employee being displayed)
        if (Employee.EmployeeId != _previousEmployeeId)
        {
            _previousEmployeeId = Employee.EmployeeId;
            return true;
        }
        // Skip re-render if parent re-rendered but this card's data is unchanged
        return false;
    }
}

// DataGrid with search — prevent re-render on every keystroke
public partial class EmployeeDataGrid
{
    private string _searchTerm = string.Empty;
    private string _previousSearch = string.Empty;

    protected override bool ShouldRender()
    {
        if (_searchTerm == _previousSearch) return false;
        _previousSearch = _searchTerm;
        return true;
    }
}
```

Caution: a `ShouldRender` that only checks the id will skip renders when *other* fields of the same
record change (e.g. an edited name). Compare everything the markup displays, or use an immutable
record and compare references. Comment the reasoning (see `blazor-comments-documentation`).

## StateHasChanged — when and how

Blazor calls `StateHasChanged` **automatically** after event handlers and lifecycle methods. Call
it manually **only** when state changes from:

- a **timer** callback,
- a **background thread**,
- a **SignalR hub** (or other non-UI event) callback.

In those cases always marshal back with **`await InvokeAsync(StateHasChanged)`** (🚫 the hook
blocks a bare `StateHasChanged()` inside timer and hub callbacks).

```csharp
// ✅ Automatic — Blazor calls StateHasChanged after event handlers automatically
private async Task LoadAsync()
{
    _employees = await EmployeeService.GetAllAsync();
    // No StateHasChanged needed — Blazor re-renders after this method completes
}

// ✅ Manual call required — updating from a timer callback (not a UI event)
private System.Threading.Timer? _refreshTimer;

protected override void OnInitialized()
{
    // Timer fires on a background thread — must use InvokeAsync to marshal
    // the state update back to the Blazor synchronisation context
    _refreshTimer = new System.Threading.Timer(async _ =>
    {
        _lastUpdated = DateTime.Now;
        await InvokeAsync(StateHasChanged);  // Thread-safe UI update
    }, null, TimeSpan.Zero, TimeSpan.FromSeconds(30));
}
// ...and dispose _refreshTimer in Dispose (see blazor-component-lifecycle)

// ✅ Manual call required — updating state from a SignalR hub callback
hubConnection.On<EmployeeDto>("EmployeeUpdated", async updated =>
{
    _employees = _employees.Select(e =>
        e.EmployeeId == updated.EmployeeId ? updated : e).ToList();
    await InvokeAsync(StateHasChanged);  // SignalR callbacks run on a thread pool thread
});

// ❌ WRONG — calling StateHasChanged inside a normal event handler is redundant
private void HandleClick()
{
    _count++;
    StateHasChanged();  // Not needed — Blazor calls this automatically after HandleClick
}
```

Exception: inside a long-running async handler you may call `StateHasChanged()` mid-way to show
progress (e.g. after setting `_isLoading = true` before a second await) — comment why.

## Virtualization — rendering large lists

Rendering thousands of DOM elements forces the browser to lay out and paint them all. The built-in
**`Virtualize`** component renders only the rows visible in the viewport.

```razor
@* ✅ CORRECT — Virtualize renders only visible rows, not all 10,000 *@
<div style="height: 500px; overflow-y: auto">
    <Virtualize Items="_allEmployees" Context="emp" OverscanCount="5">
        <ItemContent>
            <EmployeeCard @key="emp.EmployeeId" Employee="emp" />
        </ItemContent>
        <Placeholder>
            <div class="loading-placeholder">Loading...</div>
        </Placeholder>
    </Virtualize>
</div>

@* For data fetched from an API — use ItemsProvider for server-side paging *@
<Virtualize ItemsProvider="LoadEmployeesAsync" Context="emp" ItemSize="60">
    <EmployeeCard @key="emp.EmployeeId" Employee="emp" />
</Virtualize>

@code {
    // ItemsProvider is called with the current viewport range — fetches only what is visible
    private async ValueTask<ItemsProviderResult<EmployeeDto>> LoadEmployeesAsync(
        ItemsProviderRequest request)
    {
        var result = await EmployeeService.GetPagedAsync(
            request.StartIndex, request.Count, request.CancellationToken);
        return new ItemsProviderResult<EmployeeDto>(result.Items, result.TotalCount);
    }
}
```

- Use `ItemsProvider` when data comes from an API or database — pass `request.CancellationToken`.
- Set `ItemSize` close to the real row height; give the container a fixed height and scroll.
- Prefer virtualization over client-side paging of very large in-memory lists.

## Review checklist

- [ ] List items / expensive leaves override `ShouldRender` comparing what they display.
- [ ] No redundant `StateHasChanged()` in event handlers; timer/hub callbacks use
      `InvokeAsync(StateHasChanged)`.
- [ ] Large lists use `Virtualize` (`ItemsProvider` for remote data).
