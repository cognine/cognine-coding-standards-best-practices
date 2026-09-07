---
name: web-api-controllers
description: Use when writing or reviewing traditional ASP.NET Core Web API controllers - controller actions, API versioning setup, or action filters. Not applicable to FastEndpoints projects (see fastendpoints-repr instead).
---

# Traditional Web API Controllers

## Thin controller pattern

Controllers are HTTP adapters: they translate HTTP into a service call and
a service result into an HTTP response. Nothing more.

**Golden rule:** if a controller action can't be understood in five
seconds, business logic has leaked into it. An action longer than ~10
lines is a strong signal to move logic into the Application layer.

```csharp
[HttpPost]
[ProducesResponseType(typeof(EmployeeResponse), 201)]
[ProducesResponseType(typeof(ValidationProblemDetails), 422)]
public async Task<IActionResult> Create(
    [FromBody] CreateEmployeeRequest request, CancellationToken ct)
{
    var dto = _mapper.Map<CreateEmployeeDto>(request);
    var result = await _service.CreateAsync(dto, ct);
    return CreatedAtAction(nameof(GetById), new { id = result.EmployeeId },
        _mapper.Map<EmployeeResponse>(result));
}
```

No `if`/business-rule branching, no direct data access, no manual
validation logic inside the action body — those belong in validators and
the Application service.

## API versioning

All APIs are versioned from day one, using the URL segment scheme
(`/api/v1/...`, `/api/v2/...`) as the organisation standard:

```csharp
builder.Services.AddApiVersioning(options =>
{
    options.DefaultApiVersion = new ApiVersion(1, 0);
    options.AssumeDefaultVersionWhenUnspecified = true;
    options.ReportApiVersions = true;
    options.ApiVersionReader = new UrlSegmentApiVersionReader();
}).AddApiExplorer(options =>
{
    options.GroupNameFormat = "'v'VVV";
    options.SubstituteApiVersionInUrl = true;
});

[ApiController]
[Route("api/v{version:apiVersion}/employees")]
[ApiVersion("1.0")]
[ApiVersion("2.0")]
public class EmployeesController : ControllerBase
{
    [HttpGet("export")]
    [MapToApiVersion("2.0")]
    public async Task<IActionResult> ExportToCsv(CancellationToken ct) { ... }

    [HttpGet("legacy-search")]
    [MapToApiVersion("1.0")]
    [Obsolete]
    public IActionResult LegacySearch() { ... }
}
```

A breaking change to a request/response contract shape requires a version
bump — see the `git-workflow` skill.

## Action filters for cross-cutting concerns

Register cross-cutting behaviour as global action filters instead of
repeating logic (or attributes) on every action:

- A `ValidateModelFilter : IActionFilter` that returns a 422
  `ValidationProblemDetails` when `ModelState.IsValid` is false — this
  removes the need for manual `if (!ModelState.IsValid)` checks in every
  action.
- An `AuditActionFilter` that logs every mutating request (POST/PUT/PATCH/
  DELETE) with method, path, user, and request id.

```csharp
builder.Services.AddControllers(options =>
{
    options.Filters.Add<ValidateModelFilter>();
    options.Filters.Add<AuditActionFilter>();
});
```

## Review checklist

- Any branching/business logic in a controller action? Move it to a
  service.
- Is every controller/route versioned?
- Is `ModelState` checked manually anywhere it could instead rely on the
  global `ValidateModelFilter`?
