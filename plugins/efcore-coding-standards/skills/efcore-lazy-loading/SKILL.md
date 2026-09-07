---
name: efcore-lazy-loading
description: Why lazy loading causes severe N+1 performance problems, why it must remain disabled by default on every project, the explicit-loading alternatives (Include for eager loading, Entry().Collection().LoadAsync() for conditional loading), and how to detect N+1 problems via EF Core query logging. Use this skill whenever configuring a DbContext in DI, writing a query that touches navigation properties, or investigating slow page loads / repeated similar SQL queries. A companion hook hard-blocks UseLazyLoadingProxies().
---

# EF Core Lazy Loading — Understand Before You Enable

**Standard: lazy loading is disabled by default on every project, with no exceptions absent a
specific, documented, justified reason.**

## How lazy loading causes problems

When enabled, accessing a navigation property (e.g. `employee.Department`) triggers an
automatic SQL query the first time it's touched, if not already loaded. In a loop over 100
employees, that's 100 hidden queries — one per employee. Because these fire from ordinary
property access rather than a visible query call, they are extremely hard to spot in code
review.

```csharp
// CONTEXT: lazy loading enabled, no Include() used

// Looks harmless in the controller
var employees = await _employeeService.GetAllAsync();   // 1 SQL query

// This view loop looks innocent...
@foreach (var emp in Model.Employees)
{
    <td>@emp.Department.Name</td>   // ← hidden SQL query fires here, for EACH employee!
}

// Result: 1 query for employees + 100 queries for departments = 101 SQL queries.
// On a list of 500 employees that's 501 queries per page load — and none of them
// appear in controller code; they fire inside the Razor view.
```

## Never enable it

```csharp
// DependencyInjection.cs — lazy loading must remain disabled
services.AddDbContext<HRDbContext>(opt =>
{
    opt.UseSqlServer(config.GetConnectionString("HRDatabase"));
    // opt.UseLazyLoadingProxies()   ← NEVER enable this
});
```

The correct approach is always **explicit loading**: eager-load with `Include()` for data you
know you'll need, or explicit-load with `Entry().Collection().LoadAsync()` for genuinely
optional/conditional data. Rule of thumb: if you need related data, load it where the query is
built — in the repository — never rely on a navigation property being silently loaded on
access.

```csharp
// WRONG — relying on lazy loading to load Department
public async Task<IList<Employee>> GetAllAsync(CancellationToken ct)
    => await _db.Employees.AsNoTracking().ToListAsync(ct);
// Accessing emp.Department anywhere after this fires a hidden SQL query

// CORRECT — eager-load Department explicitly in the query
public async Task<IList<Employee>> GetAllWithDepartmentAsync(CancellationToken ct)
    => await _db.Employees
        .AsNoTracking()
        .Include(e => e.Department)          // Loaded in a single JOIN query
        .ToListAsync(ct);

// CORRECT — explicit load when you genuinely need conditional loading
public async Task LoadLeaveRequestsAsync(Employee employee, CancellationToken ct)
{
    // Only load leave requests when explicitly requested — not on every employee fetch
    await _db.Entry(employee)
        .Collection(e => e.LeaveRequests)
        .LoadAsync(ct);
}
```

A companion hook (`check_efcore_antipatterns.py`) blocks any write that contains an active
(non-commented) `UseLazyLoadingProxies()` call.

## Detecting N+1 problems if lazy loading sneaks in

Enable EF Core's query logging at Debug level and watch for dozens of near-identical repeated
queries with different parameter values against the same table — that's an N+1 signature.

```json
// appsettings.Development.json
{
  "Logging": {
    "LogLevel": {
      "Microsoft.EntityFrameworkCore.Database.Command": "Information"
    }
  }
}
```

```csharp
// Or configure in code for more control (dev only — never ship this to production)
services.AddDbContext<HRDbContext>(opt =>
    opt.UseSqlServer(connStr)
        .LogTo(Console.WriteLine, LogLevel.Information)   // Dev only
        .EnableSensitiveDataLogging()                     // Dev only — logs param values
        .EnableDetailedErrors());                          // Dev only
```

In production, use Application Insights or a Serilog sink to capture slow queries — any query
over ~200ms deserves investigation.
