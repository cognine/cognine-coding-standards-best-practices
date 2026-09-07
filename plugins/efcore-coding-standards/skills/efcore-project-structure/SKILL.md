---
name: efcore-project-structure
description: Where EF Core is allowed to live in a Clean Architecture solution, and the naming conventions for DbContext classes, DbSet properties, entity classes, database tables, foreign keys, configuration classes, and migrations. Use this skill whenever creating or reviewing a DbContext, entity class, EF configuration class, or repository, or when deciding which project a new EF-related file belongs in.
---

# EF Core Project Structure & Naming Conventions

## Where EF Core lives in Clean Architecture

EF Core belongs **exclusively in the Infrastructure layer**. The Domain project defines
repository interfaces (what can be done); the Infrastructure project provides EF Core
implementations (how it is done). No other layer — Application, Web, or Domain — ever
references `DbContext` directly or takes a dependency on an EF Core NuGet package.

**Self-test:** if you delete the Infrastructure project, Application and Domain must still
compile without errors. If they don't, EF Core has leaked into the wrong layer — treat that as
a hard architecture violation, not a style nit.

```
MyCompany.HR.Infrastructure/
├── Persistence/
│   ├── HRDbContext.cs              // Single DbContext per bounded context
│   ├── Configurations/             // One IEntityTypeConfiguration<T> per entity
│   │   ├── EmployeeConfiguration.cs
│   │   └── DepartmentConfiguration.cs
│   ├── Repositories/                // Implements Domain/Interfaces contracts
│   │   ├── EmployeeRepository.cs
│   │   └── UnitOfWork.cs
│   └── Migrations/                  // EF auto-generated — never hand-edit
│       ├── 20250101000000_InitialCreate.cs
│       └── HRDbContextModelSnapshot.cs
└── DependencyInjection.cs           // Registers DbContext + repositories
```

A companion hook checks for the two most common forms of this leak automatically:
data annotations on domain entities, and `IQueryable<T>` escaping a repository interface (see
`efcore-dbcontext-configuration` and `efcore-queryable-vs-enumerable`).

## Naming conventions

| Element | Convention | Example |
|---|---|---|
| DbContext class | `BoundedContext` + `DbContext` | `HRDbContext`, `SalesDbContext` |
| DbSet property | Plural PascalCase | `Employees`, `Departments`, `LeaveRequests` |
| Entity class | Singular PascalCase — no EF attributes | `Employee`, `Department`, `LeaveRequest` |
| Database table | Plural PascalCase, schema-qualified | `builder.ToTable("Employees", "hr")` |
| Foreign key property | `NavigationPropertyName` + `Id` | `DepartmentId`, `ManagerId`, `ApprovedById` |
| Configuration class | `Entity` + `Configuration` | `EmployeeConfiguration` |
| Migration name | Descriptive verb phrase | `AddEmployeePhotoUrl`, `CreateLeaveRequestTable` |

Consistent naming between C# code and the database schema matters here specifically because it
keeps SQL logs, generated migrations, and query plans legible without a mental translation
step. When you create a new DbContext, entity, or configuration class, name it per this table
in the same edit — don't leave a generic name for a later rename pass.
