---
name: efcore-documentation
description: File-header requirements for EF Core source files (especially migrations), XML documentation requirements on repository interface methods including edge cases, and the rule to comment non-obvious EF query decisions (AsNoTracking, AsSplitQuery, raw SQL fallbacks) with a ticket reference. Use this skill whenever creating or editing a DbContext, repository, migration, or entity configuration file, or writing/reviewing an EF Core LINQ query.
---

# EF Core Commenting & Documentation Standards

## File header

Every EF-related source file needs a standardised header — this matters most for migration
files, which are auto-generated and otherwise give a future reader no context about what
changed or which ticket requested it.

```csharp
// ============================================================================
// File    : EmployeeRepository.cs
// Layer   : Infrastructure — Persistence/Repositories
// Author  : [Author Name] | Created: 2025-01-20
// Modified: 2025-05-10 | [Modifier] | Added GetByEmailAsync
// ============================================================================
// Summary : Implements IEmployeeRepository using EF Core 8.
//           All list queries use AsNoTracking for read-only performance.
//           Single-entity fetches use tracking so SaveChanges detects changes.
// ============================================================================
```

## XML documentation on repository interfaces

Repository interface methods are the public API the Application layer depends on every day.
Document every method — especially the edge cases a caller can't infer from the signature:
What does `GetByIdAsync` return when the ID doesn't exist? What does `search` match against?
Does `GetPagedAsync` include soft-deleted records?

```csharp
/// <summary>
/// Returns a paginated list of active employees, ordered by last name.
/// Soft-deleted employees are excluded automatically via a global query filter.
/// </summary>
/// <param name="search">
/// Optional free-text search matched against LastName and Email.
/// Pass null or empty string to return all active employees unfiltered.
/// </param>
/// <param name="page">One-based page index. Must be greater than zero.</param>
/// <param name="size">Records per page. Capped at 100 by the implementation.</param>
/// <returns>
/// A tuple of the current-page items and the total unfiltered record count.
/// The total count is used to calculate pagination controls in the UI.
/// </returns>
Task<(IList<Employee> Items, int Total)> GetPagedAsync(
    string? search, int page, int size, CancellationToken ct = default);
```

Answer the edge-case questions in the doc comment so a developer never has to read the
implementation to find out.

## Inline comments in queries

EF Core queries encode decisions that aren't obvious from the code — why `AsNoTracking` is
used, why `AsSplitQuery` is needed, why a raw SQL fallback was necessary. Comment these
decisions explicitly. A future developer who strips `AsNoTracking` "to simplify the code"
without understanding why it's there can cause a real production performance regression.

```csharp
// AsNoTracking: read-only grid feed — tracking adds ~15% overhead with no benefit.
// Measured in load test PERF-042: saving 80ms per request on the employee list page.
var employees = await _db.Employees.AsNoTracking()...

// AsSplitQuery: prevents Cartesian product explosion when including two collections.
// Without it: 100 employees × 10 skills × 5 certs = 5,000 result rows instead of 100.
var employees = await _db.Employees
    .Include(e => e.Skills)
    .Include(e => e.Certifications)
    .AsSplitQuery()
    .ToListAsync(ct);

// LINQ cannot express this recursive CTE query. Raw SQL used for the org-chart
// hierarchy traversal. Parameterised via FromSqlInterpolated — safe from injection.
// If the schema changes, update sp_GetOrgHierarchy in JIRA-2301.
```

Whenever you write `AsNoTracking()`, `AsSplitQuery()`, a compiled query, or a raw-SQL fallback,
add the matching one-to-two-line comment explaining *why*, with a ticket/measurement reference
where one exists — don't leave the reader to reverse-engineer the reasoning.
