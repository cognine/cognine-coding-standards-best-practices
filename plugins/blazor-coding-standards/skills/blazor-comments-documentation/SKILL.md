---
name: blazor-comments-documentation
description: Cognine's Blazor commenting and documentation standards - every component file (.razor and .razor.cs) begins with a header block (File, Layer, Route for routable pages, Author/Created, Modified, Summary including services used); every Parameter and CascadingParameter has an XML summary doc comment explaining meaning, whether it is required, and behaviour on change; and inline comments explain non-obvious lifecycle choices, re-render optimisations and SignalR/circuit behaviour. Use whenever creating or editing a .razor or .razor.cs file, adding a parameter or callback, or reviewing documentation in a Blazor project. Complements the file-header hook and the component-design hook that blocks undocumented parameters.
---

# Cognine Blazor — Commenting & Documentation

Companion hooks: `check_file_header.py` blocks a new `.razor` / `.razor.cs` file without the
header below (and a routable page without its `Route` line); `check_component_design.py` blocks
`[Parameter]` / `[CascadingParameter]` properties without an XML `summary` comment.

## File header — every component file

Every component file begins with a block identifying the component, its layer, the author, and a
one-paragraph summary. **Routable pages also list their route(s)** and the services they depend on.

`.razor` files use a Razor comment:

```razor
@*
============================================================================
File    : EmployeeList.razor
Layer   : Presentation — Pages/Employee
Route   : /employees
Author  : [Author Name]  │  Created: 2025-01-20
Modified: 2025-06-10 │ [Modifier] │ Added department filter
============================================================================
Summary : Routable page displaying a paginated, filterable employee list.
          Loads data via IEmployeeService injected through DI.
          Handles loading, empty, and error states explicitly.
          Uses EmployeeSearchBar and Pagination as child components.
============================================================================
*@
```

`.razor.cs` code-behind files use the same fields as `//` comments:

```csharp
// ============================================================================
// File    : EmployeeList.razor.cs
// Layer   : Presentation — Pages/Employee
// Author  : [Author Name]  │  Created: 2025-01-20
// ============================================================================
// Summary : Code-behind for EmployeeList — data loading, filtering and paging.
// ============================================================================
```

- `Layer` names the layer and folder (`Presentation — Components/Common`).
- `Route` is mandatory when the component has an `@page` directive; list every route.
- Update the `Modified` line on every significant change.
- If Claude doesn't know the author, it uses `[Author Name]` and today's date and tells the user —
  never invents a name.
- `_Imports.razor` is exempt (it isn't a component).

## XML documentation on parameters and callbacks

Every `[Parameter]` and `[CascadingParameter]` is part of the component's **public API**. Document
what it means, whether it's required, and what the component does when it changes. Undocumented
`EditorRequired` parameters are a common source of integration bugs.

```csharp
@code {
    /// <summary>
    /// The employee whose details this card displays.
    /// This parameter is required — the component renders nothing without it.
    /// </summary>
    [Parameter, EditorRequired]
    public EmployeeDto Employee { get; set; } = default!;

    /// <summary>
    /// Fired when the user clicks the Delete button and confirms the dialog.
    /// The integer argument is the EmployeeId of the deleted record.
    /// The parent is responsible for removing the employee from its list.
    /// </summary>
    [Parameter]
    public EventCallback<int> OnDeleteConfirmed { get; set; }

    /// <summary>
    /// When true, hides all edit, delete, and action buttons.
    /// Use for read-only views such as manager approval screens.
    /// Defaults to false.
    /// </summary>
    [Parameter]
    public bool IsReadOnly { get; set; }

    /// <summary>
    /// Cascading theme token consumed from the nearest ThemeProvider ancestor.
    /// Do not set this directly — it is provided by the layout.
    /// </summary>
    [CascadingParameter]
    private AppTheme Theme { get; set; } = AppTheme.Default;
}
```

For each parameter, cover: meaning; required or optional (and use `EditorRequired` when required);
default value; and for callbacks, the argument and who is responsible for what happens next.

## Inline comments — lifecycle and rendering decisions

Comment non-obvious **lifecycle choices**, **re-render optimisations**, and **SignalR/circuit
behaviour** — where Blazor differs most from MVC and where newcomers get lost. Include a ticket
reference where one exists.

```razor
@implements IDisposable
@code {
    // OnParametersSetAsync fires every time ANY parameter changes from the parent.
    // This is the correct place to reload data when a route parameter changes.
    // OnInitializedAsync fires only ONCE on first render — not on navigation changes.
    protected override async Task OnParametersSetAsync()
    {
        if (EmployeeId != _previousEmployeeId)
        {
            _previousEmployeeId = EmployeeId;
            await LoadEmployeeAsync();
        }
    }

    // ShouldRender prevents re-rendering when only _lastSearchTerm changed
    // to the same value as before (e.g. user pressed a key then deleted it).
    // Without this the grid re-renders on every keystroke. PERF-088.
    protected override bool ShouldRender()
    {
        if (_searchTerm == _previousSearchTerm) return false;
        _previousSearchTerm = _searchTerm;
        return true;
    }

    // Dispose is critical in Blazor Server — if we subscribe to events and never
    // unsubscribe, the component stays alive in memory for the lifetime of the circuit
    // even after the user navigates away. This is a memory leak.
    public void Dispose()
        => AppState.OnChange -= StateHasChanged;
}
```

Don't write comments that restate the code.

## Review checklist

- [ ] Every `.razor` / `.razor.cs` file has the header; pages include `Route`.
- [ ] Every `[Parameter]` / `[CascadingParameter]` has a `summary` doc comment.
- [ ] Non-obvious lifecycle, ShouldRender, and circuit decisions are explained.
