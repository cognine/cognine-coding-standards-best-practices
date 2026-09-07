---
name: csharp-architecture-design
description: Cognine's C# architecture and design principles - SOLID (especially Single Responsibility and Dependency Inversion via constructor injection), the Repository pattern, mandatory guard clauses / defensive coding (CMMI requirement), dependency injection lifetime rules, and the Options pattern for strongly-typed configuration. Use this skill whenever designing a new C# class/service, writing a constructor, registering services in DI, reading configuration, or reviewing a C#/.NET architecture for SOLID or CMMI compliance.
---

# Cognine C# Architecture & Design Principles

Source: Cognine C# Coding Standards & Best Practices Guide, AzureApps Practice, v1.0, Section 3.

## 3.1 SOLID principles

| Principle | Rule | Enforced by |
|---|---|---|
| S — Single Responsibility | Each class has one reason to change | Code review + SonarQube rule |
| O — Open/Closed | Open for extension, closed for modification | Code review |
| L — Liskov Substitution | Subtypes must be substitutable for base types | Code review + unit tests |
| I — Interface Segregation | Prefer small focused interfaces over large ones | Code review |
| D — Dependency Inversion | Depend on abstractions, not concretions | DI container + Roslyn analyser |

### 3.1.1 Single Responsibility — example

```csharp
// DO — each class has exactly one job
public class OrderService      { /* orchestrates order workflow */ }
public class OrderValidator    { /* validates order data only */ }
public class OrderEmailSender  { /* sends confirmation emails only */ }
public class OrderPdfGenerator { /* generates invoice PDFs only */ }

// AVOID — a "God class" that violates SRP, creates merge conflicts, is hard to test
public class OrderManager
{
    public void ProcessOrder()      { }  // orchestration
    public void SendConfirmation()  { }  // email
    public void GenerateInvoice()   { }  // PDF
    public void UpdateInventory()   { }  // stock
    public bool ValidateOrder()     { }  // validation
}
```

If you are asked to add a new unrelated responsibility to an existing class, prefer extracting
a new collaborator class over growing the existing one — and say so.

### 3.1.2 Dependency Inversion — constructor injection

All dependencies are injected as **interfaces** via the constructor. Guard clauses
(`ArgumentNullException.ThrowIfNull` or `?? throw new ArgumentNullException(...)`) enforce
non-null at construction time — this is a **CMMI Level 3 defensive coding requirement**, not
optional style.

```csharp
// SOLID-D: depend on abstractions, not concretions
public class CustomerService
{
    private readonly ICustomerRepository _repo;
    private readonly IEmailService _email;
    private readonly ILogger<CustomerService> _logger;

    public CustomerService(
        ICustomerRepository repo,
        IEmailService email,
        ILogger<CustomerService> logger)
    {
        _repo = repo ?? throw new ArgumentNullException(nameof(repo));
        _email = email ?? throw new ArgumentNullException(nameof(email));
        _logger = logger ?? throw new ArgumentNullException(nameof(logger));
    }
}
```

Never take a concrete class (e.g. `AppDbContext`, `HttpClient`, `SqlConnection`) directly in a
constructor when an abstraction is available — that's a Dependency Inversion violation and
also breaks testability.

## 3.2 Repository pattern

The Repository Pattern abstracts data access. **Domain and Application layers depend only on
the interface** (declared in Domain); the EF Core implementation lives exclusively in
Infrastructure. See the `csharp-folder-structure` skill for the layer dependency table.

```csharp
// Domain layer — interface only, no EF dependency
public interface ICustomerRepository
{
    Task<Customer?> GetByIdAsync(int id, CancellationToken ct = default);
    Task<IReadOnlyList<Customer>> GetActiveAsync(CancellationToken ct = default);
    Task AddAsync(Customer entity, CancellationToken ct = default);
}

// Infrastructure layer — EF Core implementation
public class CustomerRepository : ICustomerRepository
{
    public async Task<Customer?> GetByIdAsync(int id, CancellationToken ct)
        => await _db.Customers.AsNoTracking()
            .FirstOrDefaultAsync(c => c.Id == id, ct);
}
```

Never let a Controller or Application service call `DbContext`/EF directly — always go through
a repository interface.

## 3.3 Guard clauses & defensive coding (CMMI requirement)

**All public methods must validate their inputs at entry** — fail fast with meaningful
exceptions, before any business logic runs.

```csharp
// CMMI L3: validate all inputs — fail fast with meaningful exceptions
public async Task<Order> CreateOrderAsync(
    CreateOrderRequest request, CancellationToken ct)
{
    ArgumentNullException.ThrowIfNull(request);                          // .NET 6+
    if (request.CustomerId <= 0)
        throw new ArgumentOutOfRangeException(nameof(request.CustomerId));
    if (!request.Lines.Any())
        throw new DomainException("Order must have at least one line.");

    // Main logic here — inputs are guaranteed valid, no deeply nested ifs
    var customer = await _repo.GetByIdAsync(request.CustomerId, ct);
    return await _orderService.ProcessAsync(customer!, request, ct);
}
```

Do not bury validation inside deeply nested `if` blocks mixed with business logic — guard
clauses go first, return/throw early, and the "happy path" logic that follows should not need
further null/range checks.

## 3.4 Dependency injection registration

Every dependency must be registered with the correct lifetime:

| Lifetime | When to use | Example |
|---|---|---|
| Scoped | State per HTTP request | `DbContext`, Repositories, Application Services |
| Singleton | Stateless, shared across all requests | `IMemoryCache`, `IHttpClientFactory`, Options |
| Transient | Lightweight, short-lived, not shared | FluentValidation validators |

```csharp
// Infrastructure layer registrations
builder.Services.AddDbContext<AppDbContext>(o =>
    o.UseSqlServer(builder.Configuration.GetConnectionString("AppDb")));
builder.Services.AddScoped<ICustomerRepository, CustomerRepository>();
builder.Services.AddScoped<IOrderRepository, OrderRepository>();

// Application layer registrations
builder.Services.AddScoped<ICustomerService, CustomerService>();
builder.Services.AddMediatR(cfg => cfg.RegisterServicesFromAssembly(
    typeof(CreateCustomerCommand).Assembly));

// Cross-cutting concerns
builder.Services.AddSingleton<IMemoryCache, MemoryCache>();
```

Never register a `DbContext` or a repository as `Singleton` (they hold per-request state), and
never register something genuinely stateless as `Scoped`/`Transient` if it doesn't need to be —
default to `Scoped` for anything touching the database or per-request context.

## 3.5 Options pattern — strongly-typed configuration

Never read raw configuration values with `IConfiguration["Key:SubKey"]` scattered through the
codebase. Bind a strongly-typed options class instead, and validate it at startup.

```csharp
// appsettings.json
{
  "PaymentGateway": {
    "BaseUrl": "https://api.payments.example.com",
    "TimeoutSeconds": 30,
    "MaxRetries": 3
  }
}

// PaymentGatewayOptions.cs
public class PaymentGatewayOptions
{
    public const string Section = "PaymentGateway";
    public string BaseUrl { get; init; } = "";
    public int TimeoutSeconds { get; init; } = 30;
    public int MaxRetries { get; init; } = 3;
}

// Program.cs — bind and validate
builder.Services.AddOptions<PaymentGatewayOptions>()
    .Bind(builder.Configuration.GetSection(PaymentGatewayOptions.Section))
    .ValidateDataAnnotations()
    .ValidateOnStart();
```

## Design self-check before finishing a class/service

1. Does this class have exactly one reason to change? If not, split it.
2. Are all dependencies interfaces injected via the constructor, with null guard clauses?
3. Is any data access going through a repository interface rather than `DbContext` directly?
4. Do all public methods guard their inputs before doing any real work?
5. Is the DI registration's lifetime correct for what the service holds/shares?
6. Is any new configuration section bound via `IOptions<T>` rather than read ad hoc?
