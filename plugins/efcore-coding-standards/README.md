# EF Core Coding Standards — Claude Plugin

This plugin is generated from *Cognine's Entity Framework Core (EF Core) Coding Standards &
Best Practices Guide* (AzureApps Practice, v1.0, EF Core 7/8 on SQL Server) and turns it into
something Claude actively follows and enforces, rather than a PDF nobody re-reads before
writing a repository or a migration.

It's a standalone plugin, independent of any C#-language-level coding-standards plugin — this
one is scoped specifically to EF Core / data-access concerns.

It has two halves:

- **Skills** — guidance Claude consults *proactively* while writing, generating, or reviewing
  EF Core code (project structure, DbContext/entity configuration, query patterns, migrations,
  testing, security). Skills shape what Claude produces in the first place.
- **Hooks** — automated scripts that run on specific tool calls (`git commit`, `git branch`,
  `dotnet add package`, `dotnet ef database update`, editing a `.cs`/`.csproj` file) and
  **block** the call when it violates the standard. Hooks are the backstop for the mistakes
  that are expensive and easy to miss in review — an N+1 from silently-enabled lazy loading, a
  `FromSqlRaw` call that looks safe but isn't, a migration run against the wrong database.

## Layout

```
efcore-coding-standards/
├── .claude-plugin/
│   └── plugin.json
├── skills/
│   ├── efcore-project-structure/SKILL.md
│   ├── efcore-documentation/SKILL.md
│   ├── efcore-dbcontext-configuration/SKILL.md
│   ├── efcore-queryable-vs-enumerable/SKILL.md
│   ├── efcore-lazy-loading/SKILL.md
│   ├── efcore-joins/SKILL.md
│   ├── efcore-performance-patterns/SKILL.md
│   ├── efcore-migrations/SKILL.md
│   ├── efcore-approved-libraries/SKILL.md
│   ├── efcore-branching-strategy/SKILL.md
│   ├── efcore-testing/SKILL.md
│   └── efcore-security-practices/SKILL.md
├── hooks/
│   ├── hooks.json
│   └── scripts/
│       ├── check_commit_message.py
│       ├── check_branch_name.py
│       ├── check_approved_libraries.py
│       ├── check_security_practices.py
│       ├── check_efcore_antipatterns.py
│       └── check_migration_command.py
├── commands/
│   ├── efcore-review.md    (/efcore-review — full standards audit of current changes)
│   └── efcore-migrate.md   (/efcore-migrate <Name> — guided, safe migration workflow)
└── README.md
```

## Document section → plugin component map

| Standards doc section | Component | Type |
|---|---|---|
| 2. Naming Conventions & Project Structure | `efcore-project-structure` | Skill |
| 3. Commenting and Documentation Standards | `efcore-documentation` | Skill |
| 4. DbContext & Entity Configuration | `efcore-dbcontext-configuration` (skill) + `check_efcore_antipatterns.py` (data-annotation block) | Skill + Hook |
| 5. IEnumerable vs IQueryable | `efcore-queryable-vs-enumerable` (skill) + `check_efcore_antipatterns.py` (IQueryable-on-repository block) | Skill + Hook |
| 6. Lazy Loading | `efcore-lazy-loading` (skill) + `check_efcore_antipatterns.py` (UseLazyLoadingProxies block) | Skill + Hook |
| 7. Joins — Include vs Manual LINQ Join | `efcore-joins` | Skill |
| 8. Performance Query Patterns | `efcore-performance-patterns` | Skill |
| 9. Migration Standards | `efcore-migrations` (skill) + `check_migration_command.py` + `/efcore-migrate` | Skill + Hook + Command |
| 10. Approved Libraries | `efcore-approved-libraries` (skill) + `check_approved_libraries.py` | Skill + Hook |
| 11. Branching and Merging Standards | `efcore-branching-strategy` (skill) + `check_commit_message.py` + `check_branch_name.py` | Skill + Hooks |
| 12. Unit Testing Conventions | `efcore-testing` | Skill |
| 13. Security Practices | `efcore-security-practices` (skill) + `check_security_practices.py` | Skill + Hook |
| General review | `/efcore-review` command | Command |

## What each hook actually does

| Hook script | Fires on | Blocks when |
|---|---|---|
| `check_commit_message.py` | `git commit` (Bash) | Message doesn't match `<TICKET-ID>: <type>: <description>`, is over 72 chars, or is a placeholder like "wip"/"fix bug" (Sec 11.2). |
| `check_branch_name.py` | `git checkout -b` / `git switch -c` / `git branch <name>` (Bash) | Branch name doesn't match `feature/JIRA-{id}-{desc}`, `bugfix/BUG-{id}-{desc}`, or `hotfix/HF-{id}-{desc}` (Sec 11.1). |
| `check_approved_libraries.py` | `dotnet add package ...` (Bash), or editing/writing a `.csproj` | Package is a non-SQL-Server EF Core provider or a competing ORM/micro-ORM (Sec 10). Unknown-but-not-competing packages are allowed with an informational note. |
| `check_security_practices.py` | Writing/editing a `.cs` file | The new content contains a hardcoded connection string with credentials, SQL built via string concatenation, or — the sneaky one — `FromSqlRaw`/`ExecuteSqlRaw` given an interpolated string, which looks safe but does not parameterise (Sec 13). |
| `check_efcore_antipatterns.py` | Writing/editing a `.cs` file | The content enables `UseLazyLoadingProxies()` (Sec 6.2), puts an EF-only data annotation on something that isn't an `IEntityTypeConfiguration` class (Sec 4.2), or returns `IQueryable<T>` from a repository interface method (Sec 5.4). |
| `check_migration_command.py` | `dotnet ef database update` (Bash) | Always blocks on first use per session, requiring Claude to ask the user whether the target is local or shared/production (Sec 9.1) before it will allow the command — see below. |

All hooks **fail open** on malformed/unexpected input, and every blocking message explains
exactly which rule was violated and how to fix it, so Claude can self-correct and retry without
manual intervention in the common case.

### How the migration-safety hook works

`dotnet ef database update` must never target a shared/production database — but a hook can't
tell local and production apart from the command text alone. So instead of guessing, the hook:

1. Blocks the very first attempt in a session and tells Claude to ask the user directly whether
   the target is local or shared/production.
2. If the user says **local**, Claude re-runs the same command with a `CONFIRMED_LOCAL_DB=1`
   prefix. The hook allows it and remembers the confirmation for the rest of that session (via a
   session-scoped marker file), so it won't ask again.
3. If the user says **shared/production**, Claude should never run `database update` at all —
   it generates an idempotent SQL script (`dotnet ef migrations script --idempotent`) for the
   DBA review process instead, per Section 9.1.

The `/efcore-migrate` command walks this exact flow end-to-end, including reviewing the
generated migration file for unintended destructive operations before anything runs.

The security and anti-pattern hooks are deliberately **heuristic** — fast, local guardrails,
not a replacement for real SAST tooling or a human PR review.

## Installing

1. Copy this `efcore-coding-standards/` folder into your Claude Code plugins directory (or add
   it to your team's internal plugin marketplace).
2. Enable the plugin for the EF Core / .NET repo(s) you want it applied to.
3. Skills load automatically when relevant; hooks run automatically on the matching tool calls.
4. Run `/efcore-review` on any branch for a full standards audit, or `/efcore-migrate MyName`
   to create and safely apply a new migration.

## Maintaining this plugin

If the underlying standards document is revised (a new approved library, a changed coverage
threshold, a new anti-pattern), update the corresponding `SKILL.md` **and**, if the change
affects an automated check, the matching script in `hooks/scripts/`. The skill is what Claude
reads to do the right thing by default; the hook is what catches it if that doesn't happen.
