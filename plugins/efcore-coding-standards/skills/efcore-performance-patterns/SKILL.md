---
name: efcore-performance-patterns
description: EF Core query performance patterns - when to use AsNoTracking, always projecting with Select() instead of loading full entities, mandatory pagination for large result sets, compiled queries for high-frequency endpoints, bulk operations (ExecuteUpdateAsync/ExecuteDeleteAsync/BulkExtensions) instead of row-by-row SaveChanges, raw SQL via FromSqlInterpolated when LINQ falls short, and the full table of common performance anti-patterns. Use this skill whenever writing, generating, or reviewing any EF Core query, especially list/search/report endpoints, high-frequency lookups, or bulk import/update/delete operations.
---

# EF Core Performance Query Patterns

Query performance is one of the most common sources of production incidents in EF Core
applications. These patterns cover the most frequent mistakes: loading too much data, missing
indexes, and queries that could have been batched.

## AsNoTracking — read-only queries

The change tracker keeps a snapshot of every loaded entity so `SaveChanges` can detect
modifications. For read-only queries (anything feeding a view, report, list, or API response),
that snapshot is pure overhead. `AsNoTracking()` disables it.

| Scenario | Use tracking? | Reason |
|---|---|---|
| Loading entities to display in a list/grid | No — `AsNoTracking` | Never modified; `SaveChanges` won't be called |
| Loading an entity to update it | Yes — default | `SaveChanges` needs the original snapshot to build the UPDATE |
| Loading a DTO/projection with `Select()` | Neither — N/A | Projected queries are never tracked regardless of setting |
| Loading entities to pass to a method that may save | Yes — default | The calling method may call `SaveChanges` after modification |

```csharp
// Read-only list — AsNoTracking gives a measurable performance benefit
var employees = await _db.Employees
    .AsNoTracking()
    .Where(e => e.IsActive && e.DepartmentId == deptId)
    .Select(e => new EmployeeListDto { EmployeeId = e.EmployeeId, FullName = e.FirstName + " " + e.LastName })
    .ToListAsync(ct);

// Loading for update — tracking ON (the default)
var employee = await _db.Employees.FirstOrDefaultAsync(e => e.EmployeeId == id, ct);
if (employee is null) throw new NotFoundException($"Employee {id} not found.");
employee.TransferTo(newDepartmentId);   // EF tracks this change
await _db.SaveChangesAsync(ct);          // Generates: UPDATE hr.Employees SET ...
```

## Select projection — never load what you don't use

Without `Select()`, EF loads every column — including large binary/text columns — even if you
only need a name and email. Always project to a DTO or anonymous type containing exactly the
columns needed.

```csharp
// WRONG — loads all 25 columns including BinaryPhoto and SalaryHistory
var employees = await _db.Employees.AsNoTracking().Where(e => e.IsActive).ToListAsync(ct);

// CORRECT — SQL only fetches the columns the DTO actually uses
var employees = await _db.Employees
    .AsNoTracking()
    .Where(e => e.IsActive)
    .Select(e => new EmployeeListDto
    {
        EmployeeId = e.EmployeeId,
        FullName = e.FirstName + " " + e.LastName,
        DepartmentName = e.Department.Name,               // EF generates a JOIN automatically
        LeaveBalance = e.LeaveRequests
            .Count(lr => lr.Status == LeaveStatus.Approved && lr.Year == DateTime.UtcNow.Year)
    })
    .ToListAsync(ct);
```

## Pagination — always page large result sets

Never return every row from a large table. Apply `Skip()`/`Take()`. The count query for total
pages must run against the **filtered `IQueryable` before paging is applied** — running it
after `Take()` would always return the page size, not the true total.

```csharp
public async Task<PagedResultDto<EmployeeDto>> GetPagedAsync(int page, int pageSize, CancellationToken ct)
{
    var query = _db.Employees.AsNoTracking().Where(e => e.IsActive).OrderBy(e => e.LastName);

    var totalCount = await query.CountAsync(ct);   // Runs BEFORE paging is applied

    var items = await query
        .Skip((page - 1) * pageSize)
        .Take(pageSize)
        .Select(e => new EmployeeDto { EmployeeId = e.EmployeeId, FullName = e.FirstName })
        .ToListAsync(ct);

    return new PagedResultDto<EmployeeDto>
    {
        Items = items, TotalCount = totalCount, Page = page, PageSize = pageSize,
        TotalPages = (int)Math.Ceiling((double)totalCount / pageSize)
    };
}
```

## Compiled queries — high-frequency endpoints

Compiled queries pre-compile the LINQ expression and cache the SQL, eliminating re-compilation
overhead on hot paths (session validation, product lookup) called thousands of times per
second. Store the compiled query as a `static readonly` field.

```csharp
private static readonly Func<HRDbContext, int, Task<Employee?>> GetByIdCompiled =
    EF.CompileAsyncQuery((HRDbContext db, int id) =>
        db.Employees.FirstOrDefault(e => e.EmployeeId == id && !e.IsDeleted));

public Task<Employee?> GetByIdAsync(int id, CancellationToken ct) => GetByIdCompiled(_db, id);
```

Use compiled queries for: hot paths called >1,000 times/minute, simple queries with a small
fixed parameter set, authentication/session/lookup checks. Don't use them for: complex queries
with many optional filter conditions, or rarely-called queries where compilation cost is
negligible.

## Bulk operations

Standard `SaveChanges` processes one row per statement. For hundreds/thousands of records
(payroll import, bulk notifications), that's excessive round trips. Use EF Core 7+
`ExecuteUpdateAsync`/`ExecuteDeleteAsync`, or `EFCore.BulkExtensions` for large inserts.

```csharp
// SLOW — N separate INSERT statements
foreach (var employee in importedEmployees) { _db.Employees.Add(employee); }
await _db.SaveChangesAsync(ct);

// FAST — single batch UPDATE, no entities loaded
await _db.Employees
    .Where(e => e.DepartmentId == oldDeptId)
    .ExecuteUpdateAsync(s => s.SetProperty(e => e.DepartmentId, newDeptId)
                              .SetProperty(e => e.UpdatedAt, DateTime.UtcNow), ct);

// FAST — batch DELETE, no entities loaded
await _db.AuditLogs.Where(a => a.CreatedAt < DateTime.UtcNow.AddYears(-7)).ExecuteDeleteAsync(ct);

// FAST — EFCore.BulkExtensions for large inserts (thousands of rows)
await _db.BulkInsertAsync(importedEmployees, ct);
```

## Raw SQL — when LINQ falls short

LINQ can't express every SQL construct (recursive CTEs, MERGE, windowing functions, some
full-text search patterns). Use `FromSqlInterpolated` for queries returning entities, and
`ExecuteSqlInterpolatedAsync` for commands with no result set — both auto-parameterise.
**Never** build SQL via string concatenation (see `efcore-security-practices`).

```csharp
// CORRECT — FromSqlInterpolated: values are auto-parameterised
var employees = await _db.Employees
    .FromSqlInterpolated($"EXEC hr.sp_GetActiveEmployeesByDept {deptId}, {status}")
    .AsNoTracking()
    .ToListAsync(ct);

// CORRECT — ExecuteSqlInterpolatedAsync for commands (no result set)
await _db.Database.ExecuteSqlInterpolatedAsync($"EXEC hr.sp_ArchiveOldLeaveRequests {cutoffDate}", ct);
```

## Anti-pattern reference table

| Anti-pattern | Problem | Correct approach |
|---|---|---|
| `ToList()` before `Where()` | Loads all rows into memory, filters in C# | Keep query `IQueryable`, apply `Where()` before `ToListAsync()` |
| No `AsNoTracking()` on lists | Change tracker overhead for data never modified | Add `AsNoTracking()` to all read-only queries |
| `Include()` without projection | Loads all columns of related entities | Use `Select()` to project only needed columns |
| Multiple `Include()` on collections | Cartesian product — rows multiply | Add `AsSplitQuery()` when including 2+ collection navigations |
| `Count()` after materialisation | Counts in-memory objects | Call `CountAsync()` on the `IQueryable` before `ToListAsync()` |
| `SaveChanges` in a loop | N separate database round trips | Batch all changes, call `SaveChanges` once at the end |
| Loading an entity just to delete it | Unnecessary SELECT before DELETE | Use `ExecuteDeleteAsync()` to delete by condition directly |
| `Select *` for projections | Transfers unused columns | Always project with `Select()` to the exact shape needed |

Before finishing any query-heavy method, check it against this table — these are exactly the
patterns most likely to get flagged in review.
