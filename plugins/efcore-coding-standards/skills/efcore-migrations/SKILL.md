---
name: efcore-migrations
description: The EF Core migration workflow (create, review, apply locally, generate an idempotent script for DBA review before shared/production deployment), the rule that a database schema change is always captured as a migration, that applied migrations must never be hand-edited, and migration naming conventions. Use this skill whenever creating a migration, running dotnet ef commands, or naming a migration. A companion hook intercepts `dotnet ef database update` and requires confirming local vs. shared/production once per session before it proceeds.
---

# EF Core Migration Standards

## Creating and applying migrations

Every database schema change is captured as an EF Core migration. Migrations are code — they
are version-controlled, reviewed in pull requests, and deployed alongside application code. The
migration history table records which migrations have been applied so every environment
reaches exactly the same schema state.

**Always review the generated migration file before applying it.** EF Core sometimes generates
a drop-and-recreate operation when a simple column rename was intended — catch that in the
generated `.cs` before it runs anywhere. Once a migration has been applied to a shared
environment, it must not be hand-edited; if it's wrong, add a new corrective migration instead.

```bash
# Add a migration — use a descriptive verb phrase as the name
dotnet ef migrations add AddEmployeePhotoUrl \
    --project MyCompany.HR.Infrastructure \
    --startup-project MyCompany.HR.Web

# Review the generated .cs file — check for unintended destructive operations

# Apply to a LOCAL development database only
dotnet ef database update \
    --project MyCompany.HR.Infrastructure \
    --startup-project MyCompany.HR.Web

# Generate an idempotent SQL script for DBA review before QA / Production deployment
dotnet ef migrations script --idempotent \
    --output Scripts/Deploy_v2.5.sql
```

**Never run `dotnet ef database update` against a shared or production database.** All
production schema changes go through the DBA review process via the generated idempotent
script instead.

A companion hook (`check_migration_command.py`) enforces this mechanically: the first time in a
session that Claude tries to run `dotnet ef database update`, the hook blocks it and requires
Claude to ask the user whether the target database is **local** or **shared/production**:

- If the user confirms **local**, re-run the exact same command with `CONFIRMED_LOCAL_DB=1`
  prefixed (e.g. `CONFIRMED_LOCAL_DB=1 dotnet ef database update ...`) — the hook then allows
  it, and remembers the confirmation for the rest of the session so it won't ask again.
- If the user says **shared/production**, do not run `database update` at all — run
  `dotnet ef migrations script --idempotent` instead and hand the script to the DBA review
  process.

## Migration naming

| Good — descriptive verb phrases | Bad — vague or meaningless |
|---|---|
| `CreateEmployeeTable` | `Update` |
| `AddDepartmentForeignKey` | `FixedBug` |
| `AddEmployeePhotoUrlColumn` | `Changes` |
| `RenameEmailToWorkEmail` | `Migration1` |
| `AddIndexOnEmployeeEmail` | `DbUpdate20250115` |

Name every migration as a descriptive verb phrase describing the schema change, never a
generic placeholder — a developer should understand what a migration does from its name alone,
without opening the file.
