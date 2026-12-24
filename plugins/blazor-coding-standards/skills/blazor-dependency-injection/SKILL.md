---
name: blazor-dependency-injection
description: Cognine's Blazor dependency-injection lifetimes - Scoped is one per SignalR circuit (browser tab) in Blazor Server but effectively Singleton in WASM, Singleton is shared by all users in Blazor Server and must be thread-safe and never hold per-user data, Transient is a new instance per injection; never register DbContext or user state as Singleton; WASM API clients via AddHttpClient with the host base address; inject with [Inject] properties in code-behind or @inject in markup. Use whenever registering services in a Blazor Program.cs, injecting a service into a component, choosing a lifetime, or using DbContext from Blazor Server. Complements the DI hook that blocks Singleton DbContext or state services and DbContext/repository injection in components.
---

# Cognine Blazor — Dependency Injection

Service lifetimes in Blazor **differ from ASP.NET Core MVC**. The wrong lifetime either **leaks
one user's state to other users** (a Singleton holding user data in Blazor Server) or causes
**DbContext threading errors**. A companion hook (`hooks/scripts/check_layer_and_di.py`) blocks
the 🚫 items.

## Lifetimes

| Lifetime | Blazor Server | Blazor WASM | Use for |
|---|---|---|---|
| **Scoped** | One per SignalR **circuit** (per browser tab) | One per browser session (same as Singleton) | Services that hold per-user state — DbContext, user preferences, shopping cart, AppState |
| **Singleton** | **Shared across all users on the server — MUST be thread-safe** | Shared across the entire app (only one user anyway) | Configuration, read-only caches, application-wide settings |
| **Transient** | New instance on every injection | New instance on every injection | Lightweight stateless services, validators, factories |

## Registration

```csharp
// Program.cs — Blazor Server service registration

// Scoped — one per user circuit
builder.Services.AddScoped<IEmployeeService,  EmployeeService>();
builder.Services.AddScoped<EmployeeState>();
builder.Services.AddScoped<ICurrentUserService, BlazorCurrentUserService>();

// Singleton — shared across all users (thread-safe only!)
builder.Services.AddSingleton<IConfigService, AppConfigService>();
// ⚠️ Never register DbContext as Singleton — it is not thread-safe

// Transient — new instance per injection
builder.Services.AddTransient<IEmailValidator, FluentEmailValidator>();

// [WASM] HttpClient — base address must match the API server
builder.Services.AddHttpClient<IEmployeeService, EmployeeClientService>(
    client => client.BaseAddress = new Uri(builder.HostEnvironment.BaseAddress));
```

## Injecting into components

```csharp
// Inject in component using [Inject] attribute (code-behind)
public partial class EmployeeList
{
    [Inject] private IEmployeeService  EmployeeService { get; set; } = default!;
    [Inject] private NavigationManager Navigation      { get; set; } = default!;
    [Inject] private ILogger<EmployeeList> Logger      { get; set; } = default!;
}
```

```razor
@* Or @inject directive in .razor file *@
@inject IEmployeeService EmployeeService
@inject NavigationManager Navigation
```

## Rules

- 🚫 **Never register a DbContext or a state service as Singleton.**
- 🚫 Components never inject a **DbContext, repository, or `IUnitOfWork`** — inject Application
  service interfaces (Server) or client services (WASM). See `blazor-project-structure`.
- Inject **interfaces**, not concrete classes (except AppState classes and framework types).
- Injected properties are PascalCase without underscore (`blazor-naming-conventions`).
- **Blazor Server + EF Core (recommended practice):** a Scoped DbContext lives for the whole
  circuit and is shared by concurrent operations in that tab, which can cause "A second operation
  was started on this context" errors. Microsoft's guidance for Blazor Server is
  `IDbContextFactory<TContext>` (`AddDbContextFactory`) with a short-lived context per operation —
  implemented in Infrastructure, behind the Application service, so components are unaffected.
- Singletons in Blazor Server must be thread-safe and must not capture Scoped services
  (captive dependency).

## Review checklist

- [ ] No Singleton DbContext / state / per-user data.
- [ ] Components inject only Application/client service interfaces and framework services.
- [ ] Blazor Server data access uses a DbContext factory behind the service.
- [ ] WASM API clients registered via `AddHttpClient`.
