---
name: mvc-architecture-design
description: Cognine's ASP.NET Core MVC architecture and design principles - SOLID applied to MVC, the mandatory Service Layer pattern (IXService in Application/Services/Interfaces, XService in Implementations, business rules + repository coordination + logging + DTO return), the Repository + Unit of Work pattern (interface in Domain, EF implementation in Infrastructure, AsNoTracking for read-only), per-layer DependencyInjection.cs extension methods (AddApplication / AddInfrastructure) with correct Scoped/Transient/Singleton lifetimes, and when CQRS/MediatR is (optionally) justified. Use this skill whenever designing or writing services, repositories, DI registrations, or business logic in an MVC solution, when the user asks "where should this logic go", or when reviewing architecture. See mvc-controllers-viewmodels for the controller and ViewModel side.
---

# Cognine ASP.NET Core MVC — Architecture & Design Principles

Thin Controller and ViewModel patterns are covered in the `mvc-controllers-viewmodels` skill.

## SOLID in this MVC standard

| Principle | Concrete expectation |
|---|---|
| **S** — Single Responsibility | Controllers handle HTTP routing only. Services contain business logic only. Repositories handle data access only. A controller that validates business rules or writes SQL has multiple reasons to change. |
| **O** — Open/Closed | Add features by adding new service methods or controllers — not by editing existing tested code. Extend via composition/inheritance. |
| **L** — Liskov Substitution | Any `EmployeeService` works wherever `IEmployeeService` is expected — this is what lets mocks replace real implementations in tests. |
| **I** — Interface Segregation | If `IEmployeeService` grows to ~20 methods, split into `IEmployeeReadService` / `IEmployeeWriteService`. Read-only controllers must not depend on write operations. |
| **D** — Dependency Inversion | Controllers depend on `IEmployeeService`, never `EmployeeService`. Services depend on `IEmployeeRepository`, never `EmployeeRepository`. |

## Service Layer — the mandatory baseline

Every project uses the Service Layer pattern. Interface in
`Application/Services/Interfaces/`, implementation in `Application/Services/Implementations/`.
The Web layer only ever sees the interface.

```csharp
// Application/Services/Interfaces/IEmployeeService.cs
// This is the contract that the Web layer depends on.
// It defines WHAT the service does — not HOW.
public interface IEmployeeService
{
    Task<PagedResultDto<EmployeeDto>> GetPagedAsync(
        EmployeeFilterDto filter, CancellationToken ct = default);
    Task<EmployeeDto> GetByIdAsync(int id, CancellationToken ct = default);
    Task<EmployeeDto> CreateAsync(EmployeeCreateDto dto, CancellationToken ct = default);
    Task<EmployeeDto> UpdateAsync(int id, EmployeeUpdateDto dto, CancellationToken ct = default);
    Task              DeleteAsync(int id, CancellationToken ct = default);
}
```

A service method: **validate inputs → enforce business rules → coordinate repositories →
log the outcome → return a DTO**. It never touches HTTP, ViewModels, or DbContext.

```csharp
// Application/Services/Implementations/EmployeeService.cs
public class EmployeeService : IEmployeeService
{
    private readonly IEmployeeRepository      _repo;
    private readonly IUnitOfWork              _uow;
    private readonly IMapper                  _mapper;
    private readonly ICurrentUserService      _currentUser;
    private readonly ILogger<EmployeeService> _logger;

    // All dependencies injected via constructor — never use new() or ServiceLocator
    public EmployeeService(IEmployeeRepository repo, IUnitOfWork uow,
        IMapper mapper, ICurrentUserService currentUser,
        ILogger<EmployeeService> logger)
        => (_repo, _uow, _mapper, _currentUser, _logger)
         = (repo, uow, mapper, currentUser, logger);

    public async Task<EmployeeDto> CreateAsync(
        EmployeeCreateDto dto, CancellationToken ct = default)
    {
        // Business rule enforcement lives here, not in the controller or repository
        if (await _repo.ExistsAsync(dto.Email, ct))
            throw new DomainException(
                $"An employee with email '{dto.Email}' already exists.");

        var employee = _mapper.Map<Employee>(dto);
        employee.SetAuditCreated(_currentUser.UserId);

        await _repo.AddAsync(employee, ct);
        await _uow.SaveChangesAsync(ct);

        _logger.LogInformation(
            "Employee {Id} created by user {UserId}",
            employee.EmployeeId, _currentUser.UserId);

        return _mapper.Map<EmployeeDto>(employee);
    }
}
```

Rules:
- Constructor injection only — no `new` for dependencies, no service locator
  (`IServiceProvider.GetService` inside business code).
- Throw `NotFoundException` / `DomainException` (from `Domain/Exceptions`) for expected
  failures — `ExceptionHandlingMiddleware` maps them to 404 / 409. Don't return error codes or
  `null` sentinels to controllers.
- Accept and pass through `CancellationToken` on every async method.
- Return DTOs, never entities.

## Repository pattern

Interface in **Domain** (so Application can depend on it without depending on
Infrastructure); EF Core implementation in **Infrastructure** — the only place in the
solution that knows EF Core.

```csharp
// Domain/Interfaces/IEmployeeRepository.cs
public interface IEmployeeRepository
{
    Task<Employee?> GetByIdAsync(int id, CancellationToken ct = default);
    Task<(IList<Employee> Items, int Total)> GetPagedAsync(
        string? search, int page, int size, CancellationToken ct = default);
    Task<bool> ExistsAsync(string email, CancellationToken ct = default);
    Task       AddAsync(Employee e, CancellationToken ct = default);
    void       Update(Employee e);
    void       Remove(Employee e);
}

// Infrastructure/Persistence/Repositories/EmployeeRepository.cs
public class EmployeeRepository : IEmployeeRepository
{
    private readonly HRDbContext _db;
    public EmployeeRepository(HRDbContext db) => _db = db;

    public async Task<(IList<Employee>, int)> GetPagedAsync(
        string? search, int page, int size, CancellationToken ct)
    {
        // AsNoTracking is used because this query feeds a read-only list.
        // It reduces EF overhead by not maintaining change-tracking state.
        var q = _db.Employees.AsNoTracking().Where(e => !e.IsDeleted);

        if (!string.IsNullOrWhiteSpace(search))
            q = q.Where(e => e.LastName.Contains(search)
                          || e.Email.Contains(search));

        var total = await q.CountAsync(ct);
        var items = await q.OrderBy(e => e.LastName)
                           .Skip((page - 1) * size).Take(size)
                           .ToListAsync(ct);
        return (items, total);
    }
}
```

EF Core 10 query performance (projection, bounded results, keyset pagination, set-based
`ExecuteUpdate/Delete`, no SaveChanges in loops) is covered in `mvc-efcore-data-access`;
async/cancellation rules in `mvc-async-concurrency`.

Rules: repositories return materialised `IList<T>` / entities (not `IQueryable<T>`);
`SaveChangesAsync` is called through `IUnitOfWork` by the service, not inside each repository
method; use `AsNoTracking()` for read-only queries; soft-deleted rows are filtered.

## Dependency injection — per-layer `DependencyInjection.cs`

Each layer registers its own services through a static `IServiceCollection` extension.
`Program.cs` only calls the extensions, keeping it short; swapping Infrastructure changes only
`Infrastructure/DependencyInjection.cs`.

```csharp
// Application/DependencyInjection.cs
public static class DependencyInjection
{
    public static IServiceCollection AddApplication(this IServiceCollection services)
    {
        // Services are Scoped — one instance per HTTP request.
        // Correct for services that depend on Scoped repositories.
        services.AddScoped<IEmployeeService, EmployeeService>();
        services.AddScoped<IPayrollService,  PayrollService>();
        services.AddScoped<ILeaveService,    LeaveService>();

        // AddAutoMapper scans the assembly for all Profile subclasses
        services.AddAutoMapper(typeof(DependencyInjection).Assembly);

        // AddValidatorsFromAssembly scans for all AbstractValidator<T> classes
        services.AddValidatorsFromAssembly(typeof(DependencyInjection).Assembly);

        return services;
    }
}

// Infrastructure/DependencyInjection.cs
public static class DependencyInjection
{
    public static IServiceCollection AddInfrastructure(
        this IServiceCollection services, IConfiguration config)
    {
        // EnableRetryOnFailure handles transient SQL errors automatically.
        // Always use the connection string from config — never hardcode it.
        services.AddDbContext<HRDbContext>(opt =>
            opt.UseSqlServer(config.GetConnectionString("HRDatabase"),
                sql => sql.EnableRetryOnFailure(3)));

        services.AddScoped<IEmployeeRepository, EmployeeRepository>();
        services.AddScoped<IUnitOfWork,         UnitOfWork>();
        services.AddTransient<IMailService,     SmtpMailService>();
        services.AddSingleton<IFileStorageService, AzureBlobStorageService>();

        services.AddIdentity<ApplicationUser, ApplicationRole>()
                .AddEntityFrameworkStores<HRDbContext>();

        return services;
    }
}

// Program.cs — stays short and readable
builder.Services.AddApplication();
builder.Services.AddInfrastructure(builder.Configuration);
```

### Lifetime guide (from the examples above)

| Registration | Lifetime | Why |
|---|---|---|
| Application services | **Scoped** | Depend on scoped repositories / DbContext |
| Repositories, `IUnitOfWork`, DbContext | **Scoped** | One DbContext per request |
| Lightweight stateless helpers (e.g. `IMailService`) | Transient | No shared state |
| Thread-safe, expensive-to-create clients (e.g. Blob storage) | Singleton | Reuse connection resources |

Never inject a Scoped service into a Singleton (captive dependency). Never register services
directly in `Program.cs` beyond calling the layer extensions plus Web-layer concerns
(controllers, filters, auth, health checks).

## Optional advanced pattern — CQRS / MediatR

CQRS/MediatR is **optional**. Default to the Service Layer. Recommend CQRS only when the
project shows **three or more** of these indicators:

- 15+ service methods that are becoming difficult to unit test in isolation
- A clear need to separate read models from write models (different shapes)
- Cross-cutting pipeline behaviour needed: audit logging, retry, caching
- Event-driven workflows: domain events triggering side effects asynchronously
- Team size > 5 developers working on the same bounded context concurrently

Stay with the Service Layer for: standard CRUD apps (admin portals, dashboards, internal
tools), small teams or solo developers, when fast onboarding of juniors matters, or when the
extra abstractions would outnumber the benefits. Never introduce MediatR into an existing
Service Layer project without the user explicitly choosing it.
