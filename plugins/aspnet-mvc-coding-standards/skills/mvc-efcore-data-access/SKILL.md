---
name: mvc-efcore-data-access
description: Cognine's EF Core 10 data-access and performance rules for ASP.NET Core MVC - EF Core packages aligned to one major version (EF Core 10 for .NET 10), projection to DTOs + AsNoTracking for read-only queries, no unbounded result sets (filter/project/Take/paginate), keyset/seek pagination for large sequential data, AsSplitQuery or projection for Include-heavy cartesian explosion, no lazy loading in request paths (N+1), ExecuteUpdateAsync/ExecuteDeleteAsync for set-based changes, never SaveChangesAsync inside a loop, compiled queries/DbContext pooling only after measurement, and inspecting generated SQL and query plans. Use this skill whenever writing or reviewing repositories, LINQ queries, DbContext configuration, pagination, bulk updates/deletes, or EF Core package versions. Complements the hooks that block SaveChanges inside loops and misaligned EF Core package versions.
---

# Cognine ASP.NET Core MVC — EF Core 10 Data Access & Performance

The Repository + Unit of Work guidance in `mvc-architecture-design` remains in force. For .NET 10
projects using EF Core 10, add the checks below. Companion hooks block 🚫 items:
`check_async_dataaccess.py` (SaveChanges in a loop) and `check_approved_libraries.py`
(misaligned EF Core versions).

## Package alignment

🚫 Keep **all** `Microsoft.EntityFrameworkCore*` packages on the **same major version**, and use
EF Core 10 for .NET 10 projects. Mixing `Microsoft.EntityFrameworkCore.SqlServer 10.x` with
`Microsoft.EntityFrameworkCore.Design 8.x` causes runtime failures.

```xml
<!-- Directory.Packages.props -->
<PackageVersion Include="Microsoft.EntityFrameworkCore"           Version="10.0.0" />
<PackageVersion Include="Microsoft.EntityFrameworkCore.SqlServer" Version="10.0.0" />
<PackageVersion Include="Microsoft.EntityFrameworkCore.Design"    Version="10.0.0" />
```

## Read-only queries: project + AsNoTracking

Prefer **projection** to a DTO (or anonymous type) and `AsNoTracking()` when tracking isn't
needed. Projection fetches only the needed columns and skips materialising full entities.

```csharp
var items = await _db.Employees
    .AsNoTracking()
    .Where(e => !e.IsDeleted && e.DepartmentId == deptId)
    .OrderBy(e => e.LastName)
    .Select(e => new EmployeeListItemDto(e.EmployeeId, e.FirstName + " " + e.LastName, e.Email))
    .Take(pageSize)
    .ToListAsync(ct);
```

(Repositories that project directly to DTOs keep the DTO types in Application; that is
consistent with "repositories never return IQueryable".)

## Bounded results and pagination

- **Never load an unbounded result set.** Every list query has filtering, projection, `Take`, or
  pagination appropriate to the use case.
- For **large sequential datasets** where users don't jump to arbitrary pages (infinite scroll,
  exports, "next page" feeds), prefer **keyset / seek pagination**; use offset
  (`Skip`/`Take`) only where arbitrary page jumps are genuinely needed.

```csharp
// Keyset pagination — cost stays constant however deep the user scrolls
var page = await _db.Employees.AsNoTracking()
    .Where(e => e.EmployeeId > lastSeenId)
    .OrderBy(e => e.EmployeeId)
    .Take(pageSize)
    .ToListAsync(ct);
```

## Include-heavy queries and N+1

- Review queries with several `Include`s for **cartesian explosion**. Use projection, or
  `AsSplitQuery()` when it provides a **measured** benefit.
- **Avoid lazy loading in request paths** — it hides N+1 queries (one query per row when a
  navigation property is touched in a loop or a view). Don't enable `UseLazyLoadingProxies()` for
  web request workloads; load what the view needs explicitly via projection or `Include`.

## Set-based updates and deletes

Use `ExecuteUpdateAsync` / `ExecuteDeleteAsync` for set-based changes when loading and tracking
entities is unnecessary:

```csharp
// One UPDATE statement instead of loading N rows
await _db.Employees
    .Where(e => e.DepartmentId == oldDeptId)
    .ExecuteUpdateAsync(s => s.SetProperty(e => e.DepartmentId, newDeptId), ct);
```

Note that these bypass the change tracker — audit fields and domain events set in
`SaveChangesAsync` overrides are not applied automatically, so set audit columns explicitly in
the `SetProperty` calls where the audit trail requires them.

## 🚫 Never SaveChangesAsync inside a loop

```csharp
// ❌ N round-trips and N transactions
foreach (var e in employees) { e.Activate(); await _uow.SaveChangesAsync(ct); }

// ✅ One transaction / batch
foreach (var e in employees) e.Activate();
await _uow.SaveChangesAsync(ct);
```

## Advanced optimisations — measure first

Do not introduce compiled queries, DbContext pooling (`AddDbContextPool`), or other advanced
optimisations without **measuring the workload**; adopt them when profiling shows a benefit.

## Inspect the SQL

For performance-sensitive changes, inspect the **generated SQL** (`query.ToQueryString()`, EF
logging) and the **query plan**. A LINQ query that looks efficient in C# can still produce an
inefficient database query.

## Review checklist

- [ ] All EF Core packages on one major version (EF Core 10 on .NET 10).
- [ ] Read-only queries projected and `AsNoTracking()`.
- [ ] Every list query bounded; keyset pagination for large sequential data.
- [ ] No lazy loading in request paths; Include-heavy queries reviewed.
- [ ] Set-based `ExecuteUpdate/Delete` where appropriate; no `SaveChanges` in loops.
- [ ] Generated SQL / plan reviewed for performance-sensitive changes.
