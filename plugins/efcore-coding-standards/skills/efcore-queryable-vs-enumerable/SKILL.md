---
name: efcore-queryable-vs-enumerable
description: The distinction between IQueryable (a query not yet executed, still building SQL) and IEnumerable (data already loaded into memory) - the single most impactful thing to get right in EF Core. Covers the "materialising too early" trap, building queries conditionally, and why repositories must return IList<T>/IReadOnlyList<T> and never IQueryable<T>. Use this skill whenever writing, generating, or reviewing any EF Core LINQ query, a repository method signature, or a filter/search/pagination method. A companion hook hard-blocks IQueryable<T> return types on repository interfaces.
---

# IQueryable vs IEnumerable — The Most Important EF Core Distinction

Getting this wrong is one of the most common causes of .NET performance problems: a query that
accidentally loads tens of thousands of rows into memory, filters them in C#, and returns three
records.

## What's the difference?

`IQueryable<T>` represents a query that **has not executed yet**. `Where()`, `OrderBy()`,
`Select()` just add to a query expression tree; no SQL runs until a materialising call
(`ToListAsync`, `FirstOrDefaultAsync`, `CountAsync`, ...). `IEnumerable<T>` represents data
**already in memory**; any LINQ on it executes in C#, over the objects already loaded.

Think of `IQueryable` as a builder accumulating SQL clauses, and `IEnumerable` as a plain list
of C# objects that LINQ iterates over.

```csharp
// IQueryable — the query has NOT run yet. EF is building SQL.
IQueryable<Employee> query = _db.Employees;         // No SQL yet
query = query.Where(e => e.IsActive);               // Adds WHERE IsActive = 1
query = query.OrderBy(e => e.LastName);             // Adds ORDER BY
query = query.Take(25);                             // Adds TOP 25
var result = await query.ToListAsync(ct);           // NOW SQL executes — 25 rows

// IEnumerable — ALL rows are already loaded into memory
IEnumerable<Employee> all = await _db.Employees.ToListAsync(ct);  // Loads EVERY row
var active = all.Where(e => e.IsActive);            // Filters in C# — too late!
var page = active.Take(25);                         // Takes 25 from memory
// Problem: with 50,000 employees, all 50,000 were loaded just to return 25
```

## The trap: materialising too early

The most frequent mistake is calling `.ToList()` or `.AsEnumerable()` midway through building a
query. That materialises the data right there, and every subsequent LINQ call runs in C#
instead of SQL. **Keep the query as `IQueryable` until the very last step.**

```csharp
// WRONG — ToList() materialises ALL employees first; Where/OrderBy/Take run in C#
var employees = _db.Employees
    .ToList()                              // ← ALL rows loaded here
    .Where(e => e.DepartmentId == 5)       // C# in-memory filter — too late
    .OrderBy(e => e.LastName)
    .Take(25)
    .ToList();

// CORRECT — stays IQueryable until ToListAsync at the very end
var employees = await _db.Employees
    .AsNoTracking()
    .Where(e => e.DepartmentId == 5)       // Added to SQL WHERE
    .OrderBy(e => e.LastName)              // Added to SQL ORDER BY
    .Take(25)                              // Added to SQL TOP / FETCH NEXT
    .ToListAsync(ct);                      // ← SQL executes HERE
// SQL: SELECT TOP 25 * FROM hr.Employees WHERE DepartmentId = 5 AND IsDeleted = 0
//      ORDER BY LastName
```

## Building queries conditionally

`IQueryable` is composable: build it up step by step based on which filters are actually
present, and the final SQL only contains the clauses that were needed.

```csharp
public async Task<(IList<Employee>, int)> GetPagedAsync(
    EmployeeFilterDto filter, CancellationToken ct)
{
    var query = _db.Employees.AsNoTracking();   // Start IQueryable — no SQL yet

    if (!string.IsNullOrWhiteSpace(filter.SearchTerm))
        query = query.Where(e =>
            e.LastName.Contains(filter.SearchTerm) || e.Email.Contains(filter.SearchTerm));

    if (filter.DepartmentId.HasValue)
        query = query.Where(e => e.DepartmentId == filter.DepartmentId.Value);

    if (filter.Status.HasValue)
        query = query.Where(e => e.Status == filter.Status.Value);

    var total = await query.CountAsync(ct);     // COUNT with all WHERE clauses, no data loaded

    var items = await query
        .OrderBy(e => e.LastName).ThenBy(e => e.FirstName)
        .Skip((filter.Page - 1) * filter.PageSize)
        .Take(filter.PageSize)
        .ToListAsync(ct);

    return (items, total);
}
```

## When IEnumerable is correct — and the repository return-type rule

`IEnumerable` is right for data **already loaded** or genuinely in-memory collections.
**Repository methods must return `IList<T>` or `IReadOnlyList<T>` — never `IQueryable<T>`.**
Returning `IQueryable` from a repository lets callers bolt on query conditions after the
repository boundary, which can silently bypass global query filters (like the soft-delete
filter in `efcore-dbcontext-configuration`) and breaks encapsulation.

```csharp
// CORRECT — repository returns IList<T>, not IQueryable<T>
public interface IEmployeeRepository
{
    Task<IList<Employee>> GetByDepartmentAsync(int deptId, CancellationToken ct);
}

// Once data is in memory, IEnumerable operations are perfectly fine
var employees = await _repo.GetByDepartmentAsync(5, ct);              // IList<Employee>
var fullNames = employees.Select(e => $"{e.FirstName} {e.LastName}"); // in-memory OK
var seniorOnly = employees.Where(e => e.YearsOfService > 10);         // in-memory OK

// WRONG — never return IQueryable from a repository
public interface IEmployeeRepository
{
    IQueryable<Employee> GetAll();   // Leaks EF concerns out of the repository
}
```

A companion hook (`check_efcore_antipatterns.py`) scans repository interfaces for an
`IQueryable<T>` return type and blocks the write — design the method to return `IList<T>`/
`IReadOnlyList<T>` (with paging/filtering handled inside the repository) instead.
