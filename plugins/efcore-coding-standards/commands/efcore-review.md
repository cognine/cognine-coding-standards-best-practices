---
description: Review the current EF Core changes (DbContext, entities, configurations, repositories, migrations, queries) against the full EF Core coding standards and report every violation found.
---

Review the current changes (staged/unstaged git diff, or the files the user points at) against
the EF Core coding standards in full. Work through each area below, consulting the matching
skill for detail, and report concrete findings with file/line references.

1. **Project structure & naming** (`efcore-project-structure`) — EF Core only referenced from
   Infrastructure; DbContext/DbSet/entity/table/FK/configuration/migration naming conventions.
2. **Documentation** (`efcore-documentation`) — file headers present, XML docs on every
   repository interface method (including edge cases), inline comments on `AsNoTracking`/
   `AsSplitQuery`/raw-SQL decisions.
3. **DbContext & entity configuration** (`efcore-dbcontext-configuration`) — one DbContext per
   bounded context, Scoped lifetime, `ApplyConfigurationsFromAssembly`, Fluent API only (no
   data annotations on entities).
4. **IQueryable vs IEnumerable** (`efcore-queryable-vs-enumerable`) — no early materialisation,
   repositories return `IList<T>`/`IReadOnlyList<T>`, never `IQueryable<T>`.
5. **Lazy loading** (`efcore-lazy-loading`) — confirm it's disabled; any navigation-property
   access should be backed by an explicit `Include()` or `LoadAsync()`.
6. **Joins** (`efcore-joins`) — `AsSplitQuery()` present on any query with 2+ collection
   `Include()`s; manual joins used where `Include()` can't express a left outer join.
7. **Performance patterns** (`efcore-performance-patterns`) — `AsNoTracking()` on read-only
   queries, `Select()` projection instead of full entities, pagination on large result sets,
   compiled queries on hot paths, bulk operations instead of `SaveChanges` in a loop. Check
   against the anti-pattern table explicitly.
8. **Migrations** (`efcore-migrations`) — descriptive verb-phrase names, migration committed in
   the same branch/commit as its entity change, no hand-edited applied migrations.
9. **Approved libraries** (`efcore-approved-libraries`) — any new NuGet package checked against
   the approved list / banned alternatives (non-SQL-Server providers, competing ORMs).
10. **Branching & commits** (`efcore-branching-strategy`) — branch name pattern per type,
    `<TICKET>: type: description` commit format, full PR requirements checklist.
11. **Testing** (`efcore-testing`) — correct choice of Moq / InMemory / Testcontainers per
    what's actually being tested; unique in-memory database names per test.
12. **Security** (`efcore-security-practices`) — no hardcoded connection strings, no SQL string
    concatenation, and specifically no `FromSqlRaw`/`ExecuteSqlRaw` given an interpolated
    string (the easy-to-miss unsafe pattern distinct from the safe `FromSqlInterpolated`).

Finish with:
- A short **pass/fail summary table**, one row per area above.
- A prioritized list of concrete fixes, security and correctness issues (SQL injection, lazy
  loading, IQueryable leaks) first, then performance, then style/naming.
- An explicit note for any checklist item you could not personally verify (e.g. "2 peer
  reviews approved", "DBA review completed") rather than assuming it's satisfied.
