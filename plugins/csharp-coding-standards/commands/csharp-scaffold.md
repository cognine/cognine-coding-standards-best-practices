---
description: Scaffold a new .NET solution using Cognine's mandatory Clean Architecture (vertical-slice) folder structure, with .editorconfig and analyser settings pre-wired.
argument-hint: <SolutionName>
---

Scaffold a new .NET solution named `$1` (ask for the name first if it wasn't given) following
the exact layout in the `csharp-folder-structure` skill:

```
src/
  $1.Domain/            (class library) — Entities/, ValueObjects/, Interfaces/
  $1.Application/       (class library) — feature folders, each with Commands/, Queries/, Validators/
  $1.Infrastructure/    (class library) — Data/ (AppDbContext, Configurations/, Migrations/), Repositories/
  $1.API/               (ASP.NET Core Web API) — Controllers/, Middleware/
  $1.Tests/             (xUnit test project) — Unit/, Integration/
```

Steps:
1. Create the solution and each project with `dotnet new` (classlib / webapi / xunit as
   appropriate), then `dotnet sln add` each one.
2. Wire project references so the dependency direction matches the `csharp-folder-structure`
   skill's table exactly: Domain has no project references; Application → Domain;
   Infrastructure → Domain + Application; API → Application + Infrastructure; Tests → all.
3. Add a solution-root `.editorconfig` and the required `<PropertyGroup>`/analyser
   `<PackageReference>` entries to every `.csproj`, per the `csharp-linting-ci` skill.
4. Add the approved testing packages (xUnit, FluentAssertions, Moq, Bogus,
   Testcontainers.MsSql) to the Tests project per `csharp-approved-libraries` — the
   approved-libraries hook will confirm nothing unapproved slipped in.
5. Report the final `dotnet sln list` output and remind the user to run
   `git init && git checkout -b feature/<TICKET>-initial-scaffold` (which the branch-naming
   hook will validate) before their first commit.
