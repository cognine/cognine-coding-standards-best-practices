---
name: blazor-state-management
description: Cognine's Blazor state management standards - use the simplest level that works - component-local private fields, a Scoped AppState service (private state, read-only properties, an OnChange event, NotifyStateChanged) for state shared across components in a session, and Fluxor (Redux pattern) only for large apps with complex transitions, undo/redo or teams over 5 developers. Components subscribe in OnInitialized and always unsubscribe in Dispose; CascadingValue passes theme, locale or context down a tree, named or typed, with IsFixed when the value never changes. Use whenever sharing state between components, creating a State class, choosing Fluxor, or using CascadingValue/CascadingParameter. Complements the hooks that block AppState services registered as Singleton and subscriptions without unsubscribe.
---

# Cognine Blazor — State Management

## Choosing the right approach

Use the **simplest level that meets the requirements** — a full state library for a two-screen
app is unnecessary complexity.

| Scope | Approach | When to use |
|---|---|---|
| Component-local | `@code` private fields | State used only within the component and its direct children via parameters |
| Cross-component (same circuit/session) | **Scoped AppState service** | State shared across components in the same user session: filter settings, notifications, cart |
| Persistent / complex | **Fluxor** (Redux pattern) | Large apps with complex state transitions, undo/redo, time-travel debugging, or teams > 5 developers |

## AppState service pattern — the standard

A **Scoped** service holds the state and exposes an `OnChange` event. Components subscribe in
`OnInitialized` and **must unsubscribe in `Dispose`** to prevent memory leaks.

```csharp
// State/EmployeeState.cs — one instance per user circuit (Blazor Server)
//                          or per browser tab (Blazor WASM)
public class EmployeeState
{
    private EmployeeFilterDto _currentFilter = new();
    private IList<EmployeeDto> _employees    = [];

    public EmployeeFilterDto   CurrentFilter => _currentFilter;
    public IList<EmployeeDto>  Employees     => _employees;

    // Components subscribe to OnChange to know when to re-render
    public event Action? OnChange;

    public void SetFilter(EmployeeFilterDto filter)
    {
        _currentFilter = filter;
        NotifyStateChanged();
    }

    public void SetEmployees(IList<EmployeeDto> employees)
    {
        _employees = employees;
        NotifyStateChanged();
    }

    private void NotifyStateChanged() => OnChange?.Invoke();
}

// Program.cs — register as Scoped
builder.Services.AddScoped<EmployeeState>();
```

```razor
@* Component subscribing to the state service *@
@implements IDisposable
@inject EmployeeState State

@code {
    protected override void OnInitialized()
        => State.OnChange += StateHasChanged;  // Subscribe

    public void Dispose()
        => State.OnChange -= StateHasChanged;  // Always unsubscribe!
}
```

Rules:
- 🚫 State services are **Scoped**, never Singleton — in Blazor Server a Singleton is shared by
  **every user** on the server (the DI hook blocks `AddSingleton<…State>`).
- State is changed only through methods; properties are read-only; every mutation calls
  `NotifyStateChanged()`.
- 🚫 Every `OnChange +=` has a matching `-=` in `Dispose` (lifecycle hook).
- In Blazor Server, if `OnChange` may be raised from a non-UI thread, subscribe with a handler that
  marshals: `State.OnChange += OnStateChanged;` where
  `private void OnStateChanged() => InvokeAsync(StateHasChanged);`.
- Expose immutable collections (`IReadOnlyList<T>`) where callers shouldn't mutate.

## Fluxor

Adopt Fluxor only when the indicators above apply — and decide it at project level, not per
feature. Keep features in `Store/<Feature>/` (state, actions, reducers, effects), keep reducers
pure, and put API calls in effects.

## CascadingValue — passing state down a tree

`CascadingValue` pushes a value down the whole subtree without every intermediate component
declaring a parameter — right for **theme, locale, or context objects** many nested components need.

```razor
@* In a parent layout or page — push the value down *@
<CascadingValue Value="_currentTheme" Name="AppTheme">
    <CascadingValue Value="_currentUser">
        @Body
    </CascadingValue>
</CascadingValue>

@code {
    private AppTheme     _currentTheme = AppTheme.Default;
    private CurrentUser? _currentUser;
}
```

```csharp
// In any deeply nested descendant — receive without any intermediate wiring
@code {
    /// <summary>Named cascading theme from the layout. Do not set directly.</summary>
    [CascadingParameter(Name = "AppTheme")]
    private AppTheme Theme { get; set; } = AppTheme.Default;

    /// <summary>Typed cascading current user; null when anonymous.</summary>
    [CascadingParameter]
    private CurrentUser? CurrentUser { get; set; }
}
```

> ⚠️ `CascadingValue` re-renders **all descendants** when the value changes. Use
> `IsFixed="true"` when the value never changes after the initial render.

```razor
<CascadingValue Value="_appConfig" IsFixed="true">
    @Body
</CascadingValue>
```

Prefer **named** cascading values when the type is common (`string`, `bool`) to avoid accidental
matches.

## Review checklist

- [ ] Simplest adequate level chosen; Fluxor only with justification.
- [ ] AppState services Scoped, mutate via methods, notify on change.
- [ ] Every subscription unsubscribed in `Dispose`.
- [ ] `IsFixed="true"` on cascades that never change.
