---
name: mvc-project-structure
description: Cognine's mandatory Clean Architecture project split for ASP.NET Core MVC (Domain, Application, Infrastructure, Web, Tests), the allowed project-reference direction between them, and the exact folder layout inside each project (Entities/Interfaces/ValueObjects/Enums/Exceptions; Services/Interfaces + Implementations, DTOs, Validators, Mappings; Persistence/Configurations/Repositories/Migrations, ExternalServices, Identity; Controllers, ViewModels, Views, Middleware, Filters, wwwroot). Use this skill whenever creating a new MVC solution or project, adding a project reference, deciding where a new class/view/file belongs, moving files between layers, or reviewing whether code sits in the right layer. Complements the automated layer-dependency hook that checks .csproj edits and `dotnet add reference` commands.
---

# Cognine ASP.NET Core MVC — Project & Folder Structure

A companion hook (`hooks/scripts/check_csproj_rules.py`) blocks `.csproj` edits and
`dotnet add ... reference` commands that break the dependency direction below. This skill is
what Claude should follow *before* writing anything, so the hook never fires.

## Why multiple projects

Splitting the solution into separate projects lets the **compiler** enforce boundaries. A
controller in Web cannot accidentally call a DbContext because Web does not reference
Infrastructure for anything except DI wiring — breaking the rule requires a deliberate,
review-visible project reference. Never collapse layers "to keep it simple"; that is exactly
how the 'big ball of mud' starts.

| # | Layer | Project name | Depends on | Contains |
|---|---|---|---|---|
| 1 | Domain (Core) | `MyCompany.HR.Domain` | **Nothing** | Entities, Interfaces, Value Objects, Enums, Exceptions |
| 2 | Application | `MyCompany.HR.Application` | Domain only | Services, DTOs, Validators, AutoMapper Profiles |
| 3 | Infrastructure | `MyCompany.HR.Infrastructure` | Domain + Application | EF DbContext, Repositories, External Services |
| 4 | Web (Presentation) | `MyCompany.HR.Web` | Application only (+ Infrastructure **for DI wiring in Program.cs only**) | Controllers, ViewModels, Views, Middleware, Filters |
| 5 | Tests | `MyCompany.HR.Tests` | All layers | Unit, Integration, Architecture tests |

Hard rules derived from the table:

- **Domain** has no project references and **no NuGet references to EF Core, ASP.NET Core, or
  any framework** — pure C#.
- **Application** never references Infrastructure or Web, and never uses EF Core,
  `HttpContext`, or SQL. It talks to the outside world exclusively through interfaces.
- **Infrastructure** never references Web. Every class it contains implements an interface
  defined in Domain or Application — it never introduces interfaces other layers depend on.
- **Web** calls service interfaces only. The Infrastructure reference exists solely so
  `Program.cs` can call `builder.Services.AddInfrastructure(...)`; controllers, filters, views,
  and ViewModels must never use a repository or DbContext.

## Domain — zero external dependencies

```
MyCompany.HR.Domain/                     // No NuGet refs to EF, ASP.NET, etc.
├── Entities/                            // Business objects — plain C# classes
│   ├── Employee.cs
│   ├── Department.cs
│   └── LeaveRequest.cs
├── Interfaces/                          // Repository contracts (abstractions)
│   ├── IEmployeeRepository.cs           // Defines WHAT can be done, not HOW
│   └── IUnitOfWork.cs
├── ValueObjects/                        // Immutable, equality-by-value types
│   ├── Email.cs                         // Validates format; has no public setter
│   └── FullName.cs
├── Enums/
│   ├── EmployeeStatus.cs                // Active | OnLeave | Terminated
│   └── LeaveType.cs
└── Exceptions/
    ├── DomainException.cs               // Base — caught by ExceptionHandlingMiddleware
    └── NotFoundException.cs             // Thrown by services; maps to HTTP 404
```

Domain never knows how data is stored or presented — only what the business needs. Business
invariants are enforced via constructors and methods (e.g. `employee.MarkAsDeleted(...)`).

## Application — services and business logic

```
MyCompany.HR.Application/                // refs Domain only
├── Services/
│   ├── Interfaces/                      // Service contracts — what the Web layer depends on
│   │   ├── IEmployeeService.cs
│   │   ├── IPayrollService.cs
│   │   └── ILeaveService.cs
│   └── Implementations/                 // ALL business logic lives here
│       ├── EmployeeService.cs
│       ├── PayrollService.cs
│       └── LeaveService.cs
├── DTOs/                                // Data Transfer Objects — never expose entities
│   ├── EmployeeDto.cs
│   ├── EmployeeCreateDto.cs
│   ├── EmployeeUpdateDto.cs
│   └── PagedResultDto.cs
├── Validators/                          // FluentValidation — input rules
│   ├── EmployeeCreateValidator.cs
│   └── EmployeeUpdateValidator.cs
├── Mappings/                            // AutoMapper profiles
│   └── EmployeeMappingProfile.cs
├── Interfaces/                          // External service contracts (email, storage, etc.)
│   ├── IMailService.cs
│   ├── IFileStorageService.cs
│   └── ICurrentUserService.cs
└── DependencyInjection.cs               // services.AddApplication()
```

Keeping business logic here — not in controllers or repositories — is what makes every
service method unit-testable without a web server or database.

## Infrastructure — data access and external services

```
MyCompany.HR.Infrastructure/             // refs Domain + Application
├── Persistence/
│   ├── HRDbContext.cs                   // EF Core DbContext with audit trail
│   ├── Configurations/                  // IEntityTypeConfiguration<T> per entity
│   │   ├── EmployeeConfiguration.cs
│   │   └── DepartmentConfiguration.cs
│   ├── Repositories/                    // Implements IEmployeeRepository etc.
│   │   ├── EmployeeRepository.cs
│   │   └── UnitOfWork.cs
│   └── Migrations/                      // EF auto-generated — NEVER hand-edit
├── ExternalServices/
│   ├── SmtpMailService.cs               // Implements IMailService
│   └── AzureBlobStorageService.cs       // Implements IFileStorageService
├── Identity/
│   ├── ApplicationUser.cs               // Extends IdentityUser<int>
│   └── IdentityService.cs               // Implements ICurrentUserService
└── DependencyInjection.cs               // services.AddInfrastructure(config)
```

Mental model: swapping SQL Server for PostgreSQL, or SMTP for SendGrid, changes files in this
project **only**. If such a swap would touch Application or Domain, something is misplaced.

## Web — ASP.NET Core MVC presentation

```
MyCompany.HR.Web/                        // refs Application only (+ Infrastructure for DI wiring)
├── Controllers/                         // THIN — orchestrate only, no business logic
│   ├── EmployeesController.cs
│   ├── DepartmentsController.cs
│   ├── AccountController.cs
│   └── HomeController.cs
├── ViewModels/                          // One ViewModel per View — presentation shapes only
│   └── Employee/
│       ├── EmployeeListViewModel.cs
│       ├── EmployeeCreateViewModel.cs
│       └── EmployeeEditViewModel.cs
├── Views/                               // Razor .cshtml — folder matches Controller name
│   ├── Employees/
│   │   ├── Index.cshtml
│   │   ├── Create.cshtml
│   │   ├── Edit.cshtml
│   │   └── _EmployeeRow.cshtml          // Partials prefixed with _
│   ├── Shared/
│   │   ├── _Layout.cshtml
│   │   └── Error.cshtml
│   ├── _ViewImports.cshtml
│   └── _ViewStart.cshtml
├── Middleware/                          // Custom ASP.NET Core middleware
│   ├── ExceptionHandlingMiddleware.cs   // Global error handler -> RFC 7807 ProblemDetails
│   ├── CorrelationIdMiddleware.cs       // Injects X-Correlation-Id on every request
│   └── RequestLoggingMiddleware.cs      // Structured logging of request + response
├── Filters/                             // MVC Action / Result filters
│   ├── ValidateModelFilter.cs           // Returns 422 if ModelState is invalid
│   └── AuditActionFilter.cs             // Logs all POST/PUT/DELETE actions
├── Infrastructure/                      // Web-layer service implementations
│   └── CurrentUserService.cs            // Reads HttpContext.User -> ICurrentUserService
├── wwwroot/                             // Static assets — served directly by Kestrel
├── appsettings.json                     // Non-sensitive config only
├── appsettings.Development.json         // Dev overrides — never commit real secrets
└── Program.cs                           // DI registration + middleware pipeline ordering
```

The Web layer is a thin shell: it translates HTTP requests into service calls and service
results into views/responses. All meaningful work happens in Application.

## Placement quick-decision table

| You are writing... | It goes in |
|---|---|
| An entity, value object, enum, domain exception | `Domain/Entities`, `ValueObjects`, `Enums`, `Exceptions` |
| A repository interface or `IUnitOfWork` | `Domain/Interfaces` |
| A business rule / orchestration | `Application/Services/Implementations` |
| A service contract used by controllers | `Application/Services/Interfaces` |
| An email/storage/current-user contract | `Application/Interfaces` |
| A DTO / FluentValidation validator / AutoMapper profile | `Application/DTOs`, `Validators`, `Mappings` |
| A DbContext, `IEntityTypeConfiguration<T>`, repository impl | `Infrastructure/Persistence/...` |
| SMTP / Blob / third-party API client | `Infrastructure/ExternalServices` |
| A controller, ViewModel, view, partial | `Web/Controllers`, `Web/ViewModels/<Feature>`, `Web/Views/<Controller>` |
| Middleware or MVC filter | `Web/Middleware`, `Web/Filters` |
| Something that reads `HttpContext` to satisfy an Application interface | `Web/Infrastructure` |

When reviewing, flag any file that is in the wrong project or folder, and any project
reference that points the wrong way, even if it compiles.
