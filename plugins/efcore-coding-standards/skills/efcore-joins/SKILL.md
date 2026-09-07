---
name: efcore-joins
description: When to use Include()/ThenInclude() for eager loading versus manual LINQ joins, how AsSplitQuery prevents Cartesian-product row explosion when including multiple collections, when a left outer join or cross join requires manual LINQ because Include always generates an inner join, and GroupJoin for grouped/aggregated results. Use this skill whenever writing an EF Core query that loads related entities or combines multiple tables.
---

# EF Core Joins — Include vs Manual LINQ Join

EF Core offers two ways to query related data: navigation-property `Include()` (auto-generates
a SQL JOIN) and manual LINQ join expressions (full control over join type and conditions).

## Eager loading with Include — the standard approach

Use `Include()` whenever a navigation property exists and the relationship is straightforward.
`ThenInclude()` loads nested relationships.

```csharp
// Simple Include — loads Employee + Department in a single SQL JOIN
var employees = await _db.Employees
    .AsNoTracking()
    .Include(e => e.Department)
    .Where(e => e.IsActive)
    .ToListAsync(ct);

// Filtered Include (EF Core 5+) — adds a WHERE to the JOIN, not a post-load filter
var employees = await _db.Employees
    .AsNoTracking()
    .Include(e => e.LeaveRequests.Where(lr => lr.Year == DateTime.UtcNow.Year))
    .ToListAsync(ct);

// ThenInclude — nested relationships: Employee → Department → Manager
var employees = await _db.Employees
    .AsNoTracking()
    .Include(e => e.Department)
        .ThenInclude(d => d.Manager)
    .ToListAsync(ct);
```

## AsSplitQuery — preventing Cartesian explosion

Including **two or more collection navigations** (one-to-many relationships) in a single query
produces a Cartesian product: 100 employees × 10 skills × 5 certifications = 5,000 result rows
for that data. `AsSplitQuery()` tells EF Core to run a separate SQL query per collection
instead — use it whenever you `Include()` two or more collections. For a single collection
`Include()`, or reference (many-to-one) navigations, the default single-query behaviour is more
efficient — don't add `AsSplitQuery()` there.

```csharp
// PROBLEM — single JOIN query produces a Cartesian product
// 100 employees × 10 skills × 5 certs = 5,000 rows transferred from SQL Server
var employees = await _db.Employees
    .Include(e => e.Skills)          // collection navigation
    .Include(e => e.Certifications)  // another collection navigation
    .ToListAsync(ct);

// CORRECT — AsSplitQuery executes 3 separate SQL queries
// Query 1: Employees. Query 2: Skills WHERE EmployeeId IN (...).
// Query 3: Certifications WHERE EmployeeId IN (...).
// Total rows transferred: 100 + 1000 + 500 = 1,600 (vs 5,000 above).
var employees = await _db.Employees
    .AsNoTracking()
    .Include(e => e.Skills)
    .Include(e => e.Certifications)
    .AsSplitQuery()
    .ToListAsync(ct);

// Or set it as the DbContext-wide default if that's right for the workload
services.AddDbContext<HRDbContext>(opt =>
    opt.UseSqlServer(connStr, sql =>
        sql.UseQuerySplittingBehavior(QuerySplittingBehavior.SplitQuery)));
```

## Manual LINQ joins — when Include can't be used

Reach for a manual join when: there's no navigation property on the entity, you need a
**left outer join** (`Include` always generates an inner join), or you're joining to a
non-entity (a DTO or computed value).

```csharp
// INNER JOIN — only employees with a matching department
var result = await
    (from e in _db.Employees.AsNoTracking()
     join d in _db.Departments on e.DepartmentId equals d.DepartmentId
     where e.IsActive
     select new EmployeeWithDeptDto
     {
         EmployeeId = e.EmployeeId,
         FullName = e.FirstName + " " + e.LastName,
         DepartmentName = d.DepartmentName
     })
    .ToListAsync(ct);

// LEFT OUTER JOIN — all employees, even those with no manager assigned.
// Include() would silently exclude employees with no manager (inner-join behaviour).
var result = await
    (from e in _db.Employees.AsNoTracking()
     join m in _db.Employees on e.ManagerId equals m.EmployeeId into managerGroup
     from manager in managerGroup.DefaultIfEmpty()   // DefaultIfEmpty = LEFT OUTER JOIN
     select new EmployeeManagerDto
     {
         EmployeeId = e.EmployeeId,
         EmployeeName = e.FirstName + " " + e.LastName,
         ManagerName = manager != null
             ? manager.FirstName + " " + manager.LastName
             : "No Manager"
     })
    .ToListAsync(ct);
```

## GroupJoin — grouped results

`GroupJoin` is the LINQ equivalent of a SQL LEFT JOIN + GROUP BY: one result per left-side
entity, with a collection of right-side matches attached — avoiding the flat row duplication a
regular join produces.

```csharp
// One result per department, with an employee count and total salary — not a flat row per employee
var departments = await
    (from d in _db.Departments.AsNoTracking()
     join e in _db.Employees.AsNoTracking()
         on d.DepartmentId equals e.DepartmentId into deptEmployees
     select new DepartmentSummaryDto
     {
         DepartmentId = d.DepartmentId,
         DepartmentName = d.DepartmentName,
         EmployeeCount = deptEmployees.Count(),
         TotalSalary = deptEmployees.Sum(e => e.Salary)
     })
    .ToListAsync(ct);
```

Before writing any query with two or more `.Include()` calls on collections, add
`AsSplitQuery()` in the same edit — this is easy to forget and expensive to miss in review.
