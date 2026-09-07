---
name: fastendpoints-repr
description: Use when writing or reviewing FastEndpoints code - endpoint classes, request validators, pre/post processors, or endpoint groups. Not applicable to traditional Web API controllers (see web-api-controllers instead).
---

# FastEndpoints — REPR Pattern

FastEndpoints implements REPR: Request, Endpoint, Response. Each endpoint
is a single self-contained class with exactly one operation.

## One class per endpoint

```csharp
public class CreateEmployeeEndpoint : Endpoint<CreateEmployeeRequest, EmployeeResponse>
{
    private readonly IEmployeeService _service;
    private readonly IMapper _mapper;

    public CreateEmployeeEndpoint(IEmployeeService service, IMapper mapper)
        => (_service, _mapper) = (service, mapper);

    public override void Configure()
    {
        Post("api/v1/employees");
        Roles("Admin", "HRManager");
        Description(b => b.WithSummary("Create a new employee").WithTags("Employees")
            .Produces<EmployeeResponse>(201).ProducesProblem(422));
        Throttle(hitLimit: 10, durationSeconds: 60, headerName: "X-Client-Id");
    }

    public override async Task HandleAsync(CreateEmployeeRequest req, CancellationToken ct)
    {
        var dto = _mapper.Map<CreateEmployeeDto>(req);
        var result = await _service.CreateAsync(dto, ct);
        await SendCreatedAtAsync<GetEmployeeByIdEndpoint>(
            new { EmployeeId = result.EmployeeId }, _mapper.Map<EmployeeResponse>(result), cancellation: ct);
    }
}
```

If an endpoint class is growing multiple distinct operations or unrelated
branches, that's a Single Responsibility violation — split it.

## Validation is wired by convention

A validator named `<RequestType>Validator` inheriting
`AbstractValidator<TRequest>` in the same assembly is discovered and
applied automatically before `HandleAsync` runs. **Never manually call
`validator.Validate()` inside an endpoint** — if you see that, the
convention-based wiring isn't being trusted and should be removed in favor
of just defining the validator class.

```csharp
public class CreateEmployeeRequestValidator : AbstractValidator<CreateEmployeeRequest>
{
    public CreateEmployeeRequestValidator()
    {
        RuleFor(x => x.Email).NotEmpty().EmailAddress().MaximumLength(254);
        RuleFor(x => x.Salary).GreaterThan(0).LessThanOrEqualTo(500_000);
        RuleFor(x => x.DepartmentId).GreaterThan(0);
    }
}
```

A failed validation automatically returns 422 with structured field
errors — don't hand-roll that response shape.

## Pre/post processors

Use pre-processors for cross-cutting concerns scoped to a small group of
endpoints — e.g. loading a related entity and short-circuiting with 404 if
it doesn't exist — instead of duplicating that lookup inside every
`HandleAsync`:

```csharp
public class EmployeeExistsPreProcessor<TRequest> : IPreProcessor<TRequest>
    where TRequest : IHasEmployeeId
{
    public async Task PreProcessAsync(IPreProcessorContext<TRequest> ctx, CancellationToken ct)
    {
        var employee = await _service.GetByIdAsync(ctx.Request.EmployeeId, ct);
        if (employee is null) { await ctx.HttpContext.Response.SendNotFoundAsync(ct); return; }
        ctx.HttpContext.Items["Employee"] = employee;
    }
}
```

## Groups for shared configuration

Use `Group` to share route prefixes, roles, and tags across a feature
area instead of repeating the same `Configure()` boilerplate in every
endpoint of that feature:

```csharp
public class EmployeeGroup : Group
{
    public EmployeeGroup() => Configure("api/v1/employees", ep =>
    {
        ep.Description(x => x.WithTags("Employees"));
        ep.Roles("Admin", "HRManager", "Viewer");
        ep.Options(x => x.RequireAuthorization());
    });
}
```

## Review checklist

- Does each endpoint class do exactly one thing (one route, one operation)?
- Is there a matching `<Request>Validator`, and is `HandleAsync` free of
  manual validation calls?
- Could repeated per-endpoint setup (roles, tags, a common entity lookup)
  be moved into a `Group` or a pre-processor instead of copy-pasted?
