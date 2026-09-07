---
name: efcore-approved-libraries
description: The approved NuGet package list for EF Core projects (Microsoft.EntityFrameworkCore + SqlServer + Tools + InMemory, EFCore.BulkExtensions, Bogus, Respawn, Testcontainers.MsSql) and their minimum versions. Use this skill whenever adding a NuGet package related to data access, ORM, database testing, or test-data generation, or reviewing a .csproj / package reference in an EF Core project. This complements the automated approved-libraries hook that checks `dotnet add package` calls and .csproj edits.
---

# EF Core Approved Libraries

A companion hook (`check_approved_libraries.py`) intercepts `dotnet add package` commands and
`.csproj` edits and reacts when a package isn't on this list. This skill is the reference to
consult *before* reaching for a library.

## Approved library table

| Package | Version | Purpose |
|---|---|---|
| `Microsoft.EntityFrameworkCore` | ≥ 8.0 | Core ORM library — always match version across all EF packages |
| `Microsoft.EntityFrameworkCore.SqlServer` | ≥ 8.0 | SQL Server database provider |
| `Microsoft.EntityFrameworkCore.Tools` | ≥ 8.0 | CLI migration commands (`dotnet ef`) |
| `Microsoft.EntityFrameworkCore.InMemory` | ≥ 8.0 | In-memory provider for unit tests — fast, no database required |
| `EFCore.BulkExtensions` | ≥ 7.0 | High-performance bulk insert/update/delete for large datasets |
| `Bogus` | ≥ 34 | Realistic fake data generation for database seeding in development |
| `Respawn` | ≥ 6.0 | Fast database reset between integration tests — faster than recreating the DB |
| `Testcontainers.MsSql` | ≥ 3.8 | Real SQL Server in Docker for integration tests |

Keep every `Microsoft.EntityFrameworkCore*` package on the same major/minor version across a
solution — a version mismatch between the core package and the SQL Server provider is a common
source of confusing runtime errors.

## What to avoid

These standards apply to **EF Core 7/8 on SQL Server specifically** (Section 1). That framing
rules out a few categories of package even though they're not spelled out as a line-item ban:

- A different EF Core database provider (SQLite, Npgsql/PostgreSQL, Pomelo/MySQL) — the
  standard is SQL Server; adding another provider means the app is no longer following it.
- A competing micro-ORM or ORM (e.g. Dapper, NHibernate, Linq2Db) as the primary data-access
  library — EF Core is the standard ORM for this organisation (Section 1). Section 8.6 already
  covers the legitimate escape hatch for raw SQL EF Core can't express
  (`FromSqlInterpolated`/`ExecuteSqlInterpolatedAsync`), so there's rarely a real need to bring
  in a second data-access library.
- `NUnit`/`xUnit` alternatives or `AutoFixture` in place of `Bogus` for EF-related test data —
  not banned outright, but check the approved list above first.

If a genuinely new capability is needed and nothing here covers it, say so explicitly rather
than silently adding a package — the hook will flag anything not on the approved list with an
informational note either way.
