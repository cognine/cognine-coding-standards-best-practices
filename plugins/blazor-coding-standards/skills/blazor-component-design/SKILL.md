---
name: blazor-component-design
description: Cognine's Blazor component design principles - single responsibility (describe the component in one sentence without 'and'; split when it exceeds about 200 lines or becomes hard to test), the code-behind pattern (markup in .razor, logic in a .razor.cs partial class; under about 30 lines of code may stay inline), EventCallback (never Action or Func returning Task) for every component event parameter so the parent re-renders, and the @key directive with a stable unique id on every @foreach-rendered component or element. Use whenever creating, splitting, or reviewing a Blazor component, adding parameters or callbacks, or rendering a list. Complements the component-design hook that blocks Action/Func-Task event parameters, list items without @key, plain HTML forms and undocumented parameters, and notes oversized components.
---

# Cognine Blazor — Component Design Principles

A companion hook (`hooks/scripts/check_component_design.py`) blocks the 🚫 items and prints a
note when a component grows past the size guidance.

## Single responsibility

A component does **exactly one thing**. When it becomes hard to test or exceeds **around 200
lines**, split it into smaller focused components.

Mental test: describe the component in one sentence **without using "and"**.
"EmployeeList displays a paginated list of employees" — one responsibility.
"EmployeeList loads data, renders the list, handles search, manages the delete dialog, and exports
to Excel" — needs splitting.

```razor
@* ✅ CORRECT — EmployeeList.razor delegates to focused child components *@
@page "/employees"
@attribute [Authorize]

@inject IEmployeeService EmployeeService
@inject ILogger<EmployeeList> Logger

<PageTitle>Employees │ HR Portal</PageTitle>

@* Each child component handles ONE responsibility *@
<EmployeeSearchBar Filter="_filter" OnFilterChanged="HandleFilterChanged" />

@if (_isLoading)
{
    <LoadingSpinner Message="Loading employees..." />
}
else if (_errorMessage is not null)
{
    <ErrorAlert Message="@_errorMessage" OnRetry="LoadAsync" />
}
else if (!_employees.Any())
{
    <EmptyState Message="No employees found matching your search." />
}
else
{
    @foreach (var emp in _employees)
    {
        <EmployeeCard @key="emp.EmployeeId" Employee="emp"
                      OnDeleteConfirmed="HandleDeleteAsync" />
    }
    <Pagination TotalCount="_totalCount" PageSize="_filter.PageSize"
                CurrentPage="_filter.Page" OnPageChanged="HandlePageChanged" />
}
```

## Component anatomy — code-behind pattern

For complex components, put **markup only** in `.razor` and move the `@code` block to a
`.razor.cs` **partial class**. Simple components with **fewer than ~30 lines of code** may keep
everything in the `.razor` file.

```razor
@* EmployeeCard.razor — markup only *@
<div class="employee-card @(IsReadOnly ? "readonly" : "")">
    <h4>@Employee.FullName</h4>
    <p class="text-muted">@Employee.DepartmentName</p>

    @if (!IsReadOnly)
    {
        <button class="btn btn-sm btn-outline-primary"
                @onclick="() => Navigation.NavigateTo($"/employees/{Employee.EmployeeId}/edit")">
            Edit
        </button>
        <button class="btn btn-sm btn-outline-danger" data-action="delete"
                @onclick="HandleDeleteClickAsync">
            Delete
        </button>
    }
</div>
```

```csharp
// EmployeeCard.razor.cs — logic only
public partial class EmployeeCard
{
    /// <summary>The employee to display. Required.</summary>
    [Parameter, EditorRequired] public EmployeeDto Employee { get; set; } = default!;

    /// <summary>Raised with the EmployeeId after the user confirms deletion.</summary>
    [Parameter] public EventCallback<int> OnDeleteConfirmed { get; set; }

    /// <summary>When true, hides the Edit and Delete buttons. Defaults to false.</summary>
    [Parameter] public bool IsReadOnly { get; set; }

    [Inject] private NavigationManager Navigation { get; set; } = default!;
    [Inject] private IDialogService DialogService { get; set; } = default!;

    private async Task HandleDeleteClickAsync()
    {
        var confirmed = await DialogService.ConfirmAsync(
            $"Delete {Employee.FullName}?",
            "This action cannot be undone.");

        if (confirmed)
            await OnDeleteConfirmed.InvokeAsync(Employee.EmployeeId);
    }
}
```

The hook notes (doesn't block) a `.razor` file whose `@code` block exceeds ~30 lines (move it to a
code-behind) and any component file over ~200 lines (consider splitting).

## EventCallback vs Action — 🚫

**Always** use `EventCallback` / `EventCallback<T>` for component event parameters — **never**
`Action<T>` or `Func<T, Task>`. `EventCallback` is Blazor-aware: it calls `StateHasChanged` on the
parent after the callback completes, so the parent re-renders with updated data. With `Action`,
the parent shows stale data until some later render.

```csharp
// ✅ CORRECT — EventCallback: automatically triggers parent StateHasChanged
[Parameter]
public EventCallback<int> OnDeleteConfirmed { get; set; }

private async Task HandleDeleteAsync()
    => await OnDeleteConfirmed.InvokeAsync(Employee.EmployeeId);
// After this returns, Blazor automatically re-renders the parent

// ✅ CORRECT — EventCallback (no generic) for callbacks with no argument
[Parameter]
public EventCallback OnRefreshRequested { get; set; }

// ❌ WRONG — Action: parent does NOT re-render after the callback fires
[Parameter]
public Action<int>? OnDeleteConfirmed { get; set; }

// ❌ WRONG — Func<Task>: also does not trigger parent StateHasChanged
[Parameter]
public Func<int, Task>? OnDeleteConfirmed { get; set; }
```

Non-event delegate parameters that return data (e.g. a `Func<TItem, string>` column value
selector on a generic table) are not events and are fine.

## The @key directive — 🚫

When rendering lists with `@foreach`, **always add `@key` with a stable unique identifier**.
Without it Blazor can't match items to DOM elements and re-renders every item when any one changes
(and can attach state/focus to the wrong row).

```razor
@* ❌ WRONG — no @key: Blazor re-renders ALL cards when any employee changes *@
@foreach (var emp in _employees)
{
    <EmployeeCard Employee="emp" OnDeleteConfirmed="HandleDeleteAsync" />
}

@* ✅ CORRECT — @key: Blazor only re-renders the card whose data changed *@
@foreach (var emp in _employees)
{
    <EmployeeCard @key="emp.EmployeeId"
                  Employee="emp"
                  OnDeleteConfirmed="HandleDeleteAsync" />
}

@* Also critical for HTML elements in dynamic lists *@
@foreach (var item in _items)
{
    <li @key="item.Id">@item.Name</li>
}
```

Use a stable id (primary key), **never** the loop index or the object instance from a list that is
re-fetched. `<option>` elements inside an `InputSelect` are exempt in the hook (they hold no
component state).

## Review checklist

- [ ] One-sentence description without "and"; no component over ~200 lines.
- [ ] Complex components use code-behind; markup-only `.razor`.
- [ ] All event parameters are `EventCallback`/`EventCallback<T>` named `On…`.
- [ ] Every `@foreach` item has a stable `@key`.
