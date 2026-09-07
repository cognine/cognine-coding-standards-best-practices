---
name: csharp-folder-structure
description: Cognine's mandatory Clean Architecture (vertical-slice) solution and folder layout for .NET projects - Domain, Application, Infrastructure, API, and Tests projects, and their allowed dependency directions. Use this skill whenever creating a new C#/.NET solution or project, scaffolding folders, deciding where a new class/file should live, or reviewing whether a change respects layer boundaries.
---

# Cognine C# Folder & File Structure

Source: Cognine C# Coding Standards & Best Practices Guide, AzureApps Practice, v1.0, Section 1.6.

All projects follow **Clean Architecture (vertical slice)** organisation. Use this layout for
any new solution, and use the dependency table to decide where new code belongs or whether a
proposed change introduces an illegal dependency.

## Canonical solution layout

```
src/
  MyApp.Domain/            Entities, ValueObjects, Domain Interfaces
  MyApp.Application/       Commands, Queries, Validators, DTOs
    Customers/
      Commands/            CreateCustomerCommand.cs + CreateCustomerHandler.cs
      Queries/              GetCustomerQuery.cs + GetCustomerHandler.cs
      Validators/           CreateCustomerValidator.cs
  MyApp.Infrastructure/    EF, Repositories, External Services
    Data/
      AppDbContext.cs
      Configurations/       CustomerConfiguration.cs
      Migrations/           (auto-generated, do not hand-edit)
    Repositories/           CustomerRepository.cs
  MyApp.API/               Controllers, Middleware, Program.cs
  MyApp.Tests/
    Unit/                   CustomerServiceTests.cs
    Integration/            CustomerRepositoryTests.cs
```

Application-layer features are organised **vertically by feature** (e.g. `Customers/`,
`Orders/`), each containing its own `Commands/`, `Queries/`, and `Validators/` — not grouped
globally by technical concern.

## Layer dependency rules

| Layer | Contains | May depend on |
|---|---|---|
| Domain | Entities, ValueObjects, Domain Interfaces | Nothing external |
| Application | Commands, Queries, Services, DTOs | Domain interfaces |
| Infrastructure | Repository impl, EF Context, External APIs | Domain + Application |
| API | Controllers, Middleware, Filters | Application + Infrastructure (DI wiring only) |
| Tests | Unit + Integration tests | All layers (test-only reference) |

**Domain must not reference Application, Infrastructure, or API.** Application may only
depend on Domain interfaces, never on Infrastructure implementations (see the
`csharp-architecture-design` skill's Dependency Inversion rule). If a proposed change points a
dependency the wrong way (e.g. `MyApp.Domain` referencing `MyApp.Infrastructure`, or a
Controller reaching directly into `AppDbContext` instead of a repository/service), call this
out as a violation before writing the code.

## What to avoid

Do not group top-level folders by technical type across the whole app — this creates
cross-cutting coupling and defeats the vertical-slice organisation:

```
✘ AVOID
src/
  Controllers/   CustomersController.cs, OrdersController.cs
  Services/      CustomerService.cs, OrderService.cs
  Repositories/  CustomerRepository.cs   ← all features flattened into one layer
```

## Placement checklist for a new file

1. Is it a pure business entity/value object/domain interface with no external dependency?
   → `MyApp.Domain`.
2. Is it a command/query/handler/validator/DTO orchestrating a use case?
   → `MyApp.Application/<Feature>/...`.
3. Does it talk to EF Core, a database, or an external API/service?
   → `MyApp.Infrastructure/...`.
4. Is it a controller, middleware, filter, or `Program.cs` wiring?
   → `MyApp.API/...`.
5. Is it a test?
   → `MyApp.Tests/Unit/...` or `MyApp.Tests/Integration/...` depending on whether it needs
      real infrastructure (see the `csharp-unit-testing` skill).
