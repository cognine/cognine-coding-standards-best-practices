---
name: blazor-naming-conventions
description: Cognine's Blazor naming conventions - PascalCase .razor component files, code-behind as Name.razor.cs, CSS isolation as Name.razor.css, routable pages in PascalCase with an @page directive, no prefixes for non-routable components (the folder organises them), PascalCase Parameter properties treated as public API, EventCallback parameters named On plus a PascalCase verb phrase, _camelCase private fields, injected services in PascalCase without an underscore, and camelCase JS interop module files. Use whenever creating, naming, renaming, or reviewing a component, page, parameter, callback, field, injected service, or JS module in a Blazor project. Complements the component-design hook that blocks EventCallback names without the On prefix and underscore-prefixed injected services.
---

# Cognine Blazor — Naming Conventions

Apply these every time you create or rename something. If existing code violates a rule, flag it
in review rather than copying the violation.

| Element | Convention | Example |
|---|---|---|
| Component file | `.razor` file, PascalCase | `EmployeeCard.razor`, `LoadingSpinner.razor` |
| Code-behind | Same name + `.razor.cs` | `EmployeeCard.razor.cs` |
| CSS isolation | Same name + `.razor.css` | `EmployeeCard.razor.css` |
| Page (routable) | PascalCase + `@page` directive | `EmployeeList.razor` with `@page "/employees"` |
| Partial (non-routable) component | No prefix needed — the folder organises it | `Components/Employee/EmployeeCard.razor` |
| `[Parameter]` property | PascalCase — treated like a public API | `EmployeeId`, `OnSave`, `IsReadOnly`, `Title` |
| `EventCallback` | `On` + PascalCase verb phrase | `OnEmployeeSaved`, `OnDeleteConfirmed`, `OnFilterChanged` |
| Private field | `_camelCase` | `_employees`, `_isLoading`, `_errorMessage`, `_selectedId` |
| Injected service | PascalCase (**no underscore**) | `EmployeeService`, `Navigation`, `Logger` |
| JS interop module | camelCase `.js` file | `employeeInterop.js`, `chartInterop.js` |

Notes:

- Unlike MVC partial views, Blazor components have **no `_` prefix** — `_` would collide with the
  private-field convention.
- Injected services are properties (`@inject` / `[Inject]`), so they follow property casing:
  `@inject IEmployeeService EmployeeService`, never `@inject IEmployeeService _employeeService`.
- **Two-way binding exception:** a callback that pairs with a bindable parameter must be named
  `{Parameter}Changed` (e.g. `Value` + `ValueChanged`) because `@bind-{Parameter}` requires it.
  These are the only `EventCallback` parameters that don't start with `On`.
- Page components end with the thing they show or do (`EmployeeList`, `EmployeeDetail`,
  `EmployeeCreate`); routes are lowercase (`/employees/create`).
- C# naming elsewhere (classes, interfaces with `I`, `Async` suffixes, PascalCase methods) follows
  the organisation's general C# conventions.

## Review checklist

- [ ] Component, code-behind and CSS files share one PascalCase name.
- [ ] Every `EventCallback` starts with `On` (or is a `{Parameter}Changed` binding callback).
- [ ] Private fields `_camelCase`; injected services PascalCase without underscore.
- [ ] JS modules camelCase (`employeeInterop.js`).
