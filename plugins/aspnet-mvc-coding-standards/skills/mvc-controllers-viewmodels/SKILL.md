---
name: mvc-controllers-viewmodels
description: Cognine's Thin Controller and ViewModel patterns for ASP.NET Core MVC - controllers as HTTP adapters only (inject service interfaces + IMapper + ILogger, map ViewModel -> DTO, call the service, return View/RedirectToAction, ~15-line action limit, no business rules / data access / SMTP in controllers), and ViewModels as the only model passed to Razor views (never domain entities or EF entities, never raw DTOs; data annotations live on ViewModels; dropdown SelectListItem data populated by the controller). Use this skill whenever writing, generating, or reviewing a controller, action method, ViewModel, Razor view @model, or form post in an MVC project. Complements the MVC anti-pattern hook that blocks controllers touching DbContext/repositories and views bound to domain entities.
---

# Cognine ASP.NET Core MVC — Thin Controllers & ViewModels

A companion hook (`hooks/scripts/check_mvc_antipatterns.py`) blocks controllers that
reference a DbContext, repository, `SqlConnection`, or `SmtpClient`, and controllers/ViewModels/
views that import or bind to `Domain.Entities` types.

## Thin Controller pattern

A controller is an **HTTP adapter — nothing more**. It receives a request, translates it into
a service call, and converts the result into a view or response. Anyone should understand an
action in five seconds.

Mental test: strip the `[HttpGet]`/`[HttpPost]` attributes and return type — the action should
read like a three-line script: *get data → call service → return result*. **An action longer
than ~15 lines almost certainly contains logic that belongs in the service layer.**

```csharp
// Web/Controllers/EmployeesController.cs
[Authorize]
public class EmployeesController : Controller
{
    private readonly IEmployeeService             _employeeService;
    private readonly IMapper                      _mapper;
    private readonly ILogger<EmployeesController> _logger;

    public EmployeesController(IEmployeeService employeeService,
        IMapper mapper, ILogger<EmployeesController> logger)
        => (_employeeService, _mapper, _logger) = (employeeService, mapper, logger);

    // GET /Employees — display the paginated list
    public async Task<IActionResult> Index(
        [FromQuery] EmployeeFilterDto filter, CancellationToken ct)
    {
        var result = await _employeeService.GetPagedAsync(filter, ct);
        // Map service result to a ViewModel — never pass DTOs directly to views
        var vm = _mapper.Map<EmployeeListViewModel>(result);
        vm.Filter = filter;
        return View(vm);
    }

    // POST /Employees/Create — handle form submission
    [HttpPost, ValidateAntiForgeryToken]
    public async Task<IActionResult> Create(
        EmployeeCreateViewModel vm, CancellationToken ct)
    {
        // ModelState is checked globally by ValidateModelFilter — no need to repeat here.
        // If we reach this line, the ViewModel passed data annotation validation.
        var dto = _mapper.Map<EmployeeCreateDto>(vm);
        await _employeeService.CreateAsync(dto, ct);
        TempData["Success"] = "Employee created successfully.";
        return RedirectToAction(nameof(Index));
    }

    // ❌ Anti-patterns — never put these in a controller
    // if (dto.Salary > 200_000 && dto.Grade < 5) ...   ← business rule, belongs in service
    // var conn = new SqlConnection(...);               ← data access, belongs in repository
    // SmtpClient.Send(new MailMessage(...));           ← external service, belongs in infra
}
```

### Controller rules

- Inject **service interfaces** (plus `IMapper`, `ILogger<T>`) only — never a DbContext,
  repository, `IUnitOfWork`, concrete service class, `SqlConnection`, or `SmtpClient`.
- No business rules, no data access, no external-service calls, no try/catch for expected
  domain errors (the `ExceptionHandlingMiddleware` handles `NotFoundException` /
  `DomainException`).
- Every state-changing action is `[HttpPost]` (or Put/Delete) **and**
  `[ValidateAntiForgeryToken]` (see `mvc-security-practices`).
- Don't repeat `if (!ModelState.IsValid)` boilerplate — `ValidateModelFilter` is registered
  globally (see `mvc-middleware-pipeline`).
- Accept `CancellationToken ct` and pass it to the service — mandatory for async I/O (see
  `mvc-async-concurrency`); never `.Result`/`.Wait()`, `Task.Run`, or fire-and-forget work.
- Expensive, public, or auth-related actions carry an `[EnableRateLimiting("...")]` policy
  (see `mvc-rate-limiting`); never return exception text to the client.
- Use `nameof(Action)` in `RedirectToAction`, never a string literal.
- Public pages opt out of the FallbackPolicy with `[AllowAnonymous]`; `[Authorize]` on the
  controller is fine but the FallbackPolicy is the real guard.

## ViewModel pattern — never expose domain entities to views

A ViewModel is shaped for exactly **one** view: exactly the properties it needs. This
(1) prevents leaking sensitive internals (password hashes, audit timestamps) into HTML, and
(2) gives presentation-only data (dropdowns, display strings, badge colours) a home that isn't
the domain entity. It also keeps **validation data annotations off the domain model** — they
belong on the ViewModel.

```csharp
// ❌ WRONG — exposes internal entity fields, couples domain to web framework
public IActionResult Create()
{
    // Never pass a domain entity or EF entity to a view
    return View(new Employee());
}

// ✅ CORRECT — controller builds a ViewModel tailored for the view
public async Task<IActionResult> Create(CancellationToken ct)
{
    // The ViewModel contains only what the Create form needs
    var vm = new EmployeeCreateViewModel
    {
        // Populate dropdowns and other presentation data from services
        Departments = await _deptService.GetSelectListAsync(ct),
    };
    return View(vm);
}

// The ViewModel — presentation-layer specific, safe to expose to views
public class EmployeeCreateViewModel
{
    [Required, MaxLength(100)]
    [Display(Name = "First Name")]
    public string FirstName { get; set; } = string.Empty;

    [Required, EmailAddress, MaxLength(254)]
    public string Email { get; set; } = string.Empty;

    [Required, Range(1, int.MaxValue, ErrorMessage = "Please select a department.")]
    public int DepartmentId { get; set; }

    // Populated by the controller — not a user input field
    public IEnumerable<SelectListItem> Departments { get; set; } = [];
}
```

### Mapping flow (per request)

```
GET:  Service → DTO → (AutoMapper) → ViewModel → View
POST: Form → ViewModel (data annotations) → (AutoMapper) → DTO → Service (FluentValidation + rules)
```

- Views' `@model` is **always** a `...ViewModel` type from `Web/ViewModels/<Feature>/`.
  Never `@model ...Domain.Entities.X`, and not a raw `...Dto` either.
- One ViewModel per view; `Create` and `Edit` get separate ViewModels even if they look alike.
- ViewModel ↔ DTO AutoMapper profiles live in the **Web** project (it is the only layer that
  knows ViewModels); Entity ↔ DTO profiles live in `Application/Mappings`.
- Non-input properties (dropdown lists, display-only text) are populated by the controller
  from services — and must be repopulated before re-rendering a view after a failed POST.

## Review checklist

- [ ] No controller touches DbContext, repositories, `IUnitOfWork`, SQL, or SMTP.
- [ ] No action body over ~15 lines; any business `if` moved into the service.
- [ ] Every POST/PUT/DELETE has `[ValidateAntiForgeryToken]`.
- [ ] Every view's `@model` is a ViewModel; no entities or DTOs passed to `View(...)`.
- [ ] Validation annotations are on ViewModels, not entities.
