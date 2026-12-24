---
name: mvc-comments-documentation
description: Cognine's ASP.NET Core MVC commenting and documentation standards: the mandatory file header block on every source file (File, Layer, Author/Created, Modified, Summary), XML documentation comments on every public class, interface and method (summary mandatory; param, returns, exception and see-cref where useful), inline comments that explain why not what, TODO/FIXME with owner and ticket, and the Razor view header comment (View, Model, Layout, Purpose, Author). Use whenever creating or editing any .cs or .cshtml file, writing comments, or reviewing documentation quality. Complements the file-header hook.
---

# Cognine ASP.NET Core MVC — Commenting & Documentation

Well-commented code is not code where every line has a comment — it is code where every
non-obvious decision is explained. A companion hook (`hooks/scripts/check_file_header.py`)
blocks creation of a new `.cs` file without the file header, or a new Razor view without
the view header.

## File header — every source file

Every source file begins with this block. It links code back to the work item that created it
and summarises the file without reading the implementation. **Update the `Modified` line on
every significant change.**

```csharp
// ============================================================================
// File    : EmployeeService.cs
// Layer   : Application — Services/Implementations
// Author  : [Author Name]  │  Created: 2025-01-20
// Modified: 2025-05-15 │ [Modifier] │ Added soft-delete support
// ============================================================================
// Summary : Implements IEmployeeService.
//           Orchestrates employee CRUD operations via IEmployeeRepository.
//           All business rule validation is performed here, not in the controller.
// ============================================================================
```

- `Layer` names the project layer and folder: `Domain — Entities`,
  `Infrastructure — Persistence/Repositories`, `Web — Controllers`, etc.
- When Claude creates a file it doesn't know the author for, use the placeholder
  `[Author Name]` and today's date, and tell the user to fill in the author — never invent a
  person's name.
- When Claude makes a significant edit to an existing file, add/update the `Modified` line
  with the date, `[Modifier]` placeholder (or the user's name if known), and a short reason.
- EF auto-generated files under `Migrations/`, `*.Designer.cs`, and `*.g.cs` are exempt.

## XML documentation on public members

Every **public** class, interface, and method has XML docs. `<summary>` is mandatory; add
`<param>`, `<returns>`, and `<exception>` wherever they add clarity, and use
`<see cref="..."/>` to link related types. Service interfaces matter most — they are the API
surface controller developers consume through IntelliSense.

```csharp
/// <summary>
/// Returns a paginated list of employees, optionally filtered by department
/// and a free-text search term matched against name and email.
/// </summary>
/// <param name="filter">
///     Search and pagination criteria. Pass a default-constructed
///     <see cref="EmployeeFilterDto"/> to return the first page unfiltered.
/// </param>
/// <param name="cancellationToken">
///     Propagates cancellation from the HTTP request lifecycle.
///     Always pass this through to all async calls.
/// </param>
/// <returns>
///     A <see cref="PagedResultDto{EmployeeDto}"/> with the current page of
///     results and the total record count for pagination rendering.
/// </returns>
/// <exception cref="ArgumentNullException">
///     Thrown when <paramref name="filter"/> is null.
/// </exception>
public async Task<PagedResultDto<EmployeeDto>> GetPagedAsync(
    EmployeeFilterDto filter,
    CancellationToken cancellationToken = default)
{ ... }
```

## Inline comments — explain WHY, not WHAT

Comment non-obvious business rules, workarounds, and performance trade-offs — with a ticket
reference where one exists. Never write a comment that merely restates the code.

```csharp
// ✅ GOOD — explains the business rule and why this approach was chosen
// GDPR Art. 17 (Right to Erasure): we soft-delete rather than hard-delete so that
// related payroll records remain intact for the statutory 7-year retention period.
// Physical removal runs via the nightly data-retention job. Ref: INFRA-089.
employee.MarkAsDeleted(deletedBy: _currentUser.UserId);

// ✅ GOOD — explains a performance trade-off with traceability
// AsNoTracking used here because this query feeds a read-only grid.
// Tracking adds ~15% overhead on large result sets with no benefit. Ref: PERF-042.
var employees = await _context.Employees.AsNoTracking()...

// ❌ BAD — the comment just restates what the code already says
// Get employee by ID
var employee = await _repo.GetByIdAsync(id);
```

### TODO / FIXME — owner + work item, always

```csharp
// ✅ TODO with owner and ticket — searchable and actionable
// TODO [JaneDoe] JIRA-2341: Replace in-process MemoryCache with distributed Redis.
//                            Required before horizontal scaling is possible.
```

Format: `// TODO [OwnerName] TICKET-123: what and why` (same for `FIXME`). A bare
`// TODO: fix later` is non-compliant. If Claude needs to leave a TODO and doesn't know the
owner/ticket, ask the user rather than inventing them.

## Razor view comments

Each view starts with a short header so a developer can understand it without tracing back to
the controller. Comment non-obvious markup (JS hooks, partial-render choices) inline with
`@* ... *@`.

```cshtml
@*
    View    : Views/Employees/Index.cshtml
    Model   : EmployeeListViewModel
    Layout  : Shared/_Layout.cshtml
    Purpose : Paginated, searchable employee list with department filter.
    Author  : [Dev Name] │ 2025-01-20
*@
@model EmployeeListViewModel

@* Render search form as a partial to keep this view focused on the list only *@
@await Html.PartialAsync("_EmployeeSearch", Model.Filter)

@* data-id is consumed by the JS row-selection handler in site.js — do not remove *@
@foreach (var emp in Model.Employees)
{
    <tr data-id="@emp.EmployeeId">
        <td>@Html.DisplayFor(_ => emp.FullName)</td>
    </tr>
}
```

`_ViewImports.cshtml` and `_ViewStart.cshtml` are exempt from the header requirement.

## Review checklist

- [ ] Every new/changed `.cs` file has the file header; `Modified` updated on significant change.
- [ ] Every public type and method has `<summary>`; params/returns/exceptions documented
      where non-obvious.
- [ ] No "what" comments; every non-obvious rule/trade-off has a "why" comment.
- [ ] Every TODO/FIXME has `[Owner]` and a ticket ID.
- [ ] Every view (incl. partials and layouts) has the view header block.
