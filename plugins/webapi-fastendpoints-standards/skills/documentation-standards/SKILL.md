---
name: documentation-standards
description: Use when creating a new C# file in a Web API or FastEndpoints project, writing a controller action, or configuring a FastEndpoints endpoint's Configure() method — covers file headers, XML doc comments, ProducesResponseType attributes, and the FastEndpoints Description() builder.
---

# Commenting and Documentation Standards

## File header

New source files should open with a standard header block:

```csharp
// ============================================================================
// File    : EmployeesController.cs
// Layer   : API — Controllers/v1
// Author  : [Author Name] | Created: YYYY-MM-DD
// Modified: YYYY-MM-DD | [Modifier] | <short description of change>
// ============================================================================
// Summary : <one or two lines describing the file's responsibility>
// ============================================================================
```

Don't invent an author name — leave the placeholder or ask, unless the
project has an established convention (e.g. populated from git config).

## XML documentation on controllers and actions (traditional Web API)

Every controller action needs an XML `<summary>` and a `<response
code="...">` entry — plus a matching `[ProducesResponseType]` attribute —
for **every** HTTP status code the action can actually return. Missing
`ProducesResponseType` attributes produce an incomplete Swagger UI that
misleads API consumers about what to expect. Before finishing an action,
enumerate every `return`/exception path and confirm each status code shows
up in both the XML comment and the attributes.

```csharp
/// <summary>
/// Returns a paginated list of employees filtered by department, status,
/// and an optional free-text search term.
/// </summary>
/// <param name="filter">Search and pagination parameters.</param>
/// <param name="ct">Propagates HTTP request cancellation.</param>
/// <response code="200">Paginated employee list returned successfully.</response>
/// <response code="400">Invalid filter parameters.</response>
/// <response code="401">Request is not authenticated.</response>
/// <response code="403">Authenticated user does not have the required role.</response>
[HttpGet]
[ProducesResponseType(typeof(PagedResponse<EmployeeResponse>), 200)]
[ProducesResponseType(typeof(ProblemDetails), 400)]
[ProducesResponseType(401)]
[ProducesResponseType(403)]
public async Task<IActionResult> GetAll(
    [FromQuery] EmployeeFilterRequest filter, CancellationToken ct)
    => Ok(await _employeeService.GetPagedAsync(filter.ToDto(), ct));
```

## FastEndpoints documentation

FastEndpoints documentation lives in `Configure()` via the `Description()`
fluent builder rather than XML comments — keep it next to the route/role
configuration it describes, and again cover every response the endpoint
can produce:

```csharp
public override void Configure()
{
    Get("api/v1/employees/{EmployeeId}");
    Roles("Admin", "HRManager", "Viewer");
    Description(b => b
        .WithName("GetEmployeeById")
        .WithSummary("Get a single employee by ID")
        .WithDescription("Returns the full employee profile for the given ID. Soft-deleted employees return 404.")
        .WithTags("Employees")
        .Produces<EmployeeResponse>(200, "application/json")
        .ProducesProblem(404)
        .ProducesProblem(401)
        .ProducesProblem(403));
}
```

## Review checklist

- Does every action/endpoint document all of its real response codes, not
  just the happy path?
- Are the XML `<response>` comments and `[ProducesResponseType]` attributes
  in sync (same set of codes on both)?
- For FastEndpoints, is `Description()` present and does `.Produces<T>()`/
  `.ProducesProblem()` match what `HandleAsync` can actually send?
