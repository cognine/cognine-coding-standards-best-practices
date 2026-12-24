---
name: mvc-platform-baseline
description: Cognine's supported .NET platform baseline for ASP.NET Core MVC: target .NET 10 LTS for new apps (supported to Nov 2028); never .NET 6/7 (out of support); .NET 8 and 9 end support Nov 2026 so existing apps need an upgrade plan; latest servicing patch in production; C# 14 via the framework's default language version (never LangVersion latest, no preview features without approval); and the ASP.NET Core 10 migration review (breaking changes, no Razor runtime compilation, no WebHostBuilder/IWebHost, no deprecated WithOpenApi, API cookie-redirect behaviour, full test runs, no warning suppression). Use whenever creating a project, choosing a TargetFramework or LangVersion, upgrading to .NET 10, or reviewing a .csproj. Complements the platform-baseline hook.
---

# Cognine ASP.NET Core MVC — Platform Baseline (.NET 10 LTS / C# 14)

These rules apply to new development and to existing code when it is touched during normal
maintenance. A companion hook (`hooks/scripts/check_platform_baseline.py`) blocks the
mechanically detectable violations listed below.

## Supported .NET / ASP.NET Core baseline

New production applications target **.NET 10 LTS** unless a documented project constraint
requires another supported target.

| Release | Status (as of Oct 2026) | Rule |
|---|---|---|
| .NET 10 | **LTS — current baseline**, supported through **November 2028** | Default for all new development |
| .NET 9 | STS — end of support **November 2026** | Do not start new long-lived projects on it without an approved reason |
| .NET 8 | Maintenance — end of support **November 2026** | Existing apps must have an upgrade plan to .NET 10 |
| .NET 6 / .NET 7 (and older) | **Out of support** | Never for new development; schedule existing apps for migration |

- Production deployments use the **latest servicing patch** of the chosen supported release.
- **Code-review rule:** reject a new project or service targeting an out-of-support framework
  unless an approved exception is documented in the work item.

### Exception marker

When a project genuinely must target something other than .NET 10 (e.g. a hosting platform not
yet on .NET 10), confirm it with the user, then record the approval next to the target framework:

```xml
<!-- framework-exception: WORK-1234 hosting platform supports net8.0 only until Q1 -->
<TargetFramework>net8.0</TargetFramework>
```

The hook accepts a new `.csproj` on .NET 8/9 only with this marker; .NET 6/7 and older are always
blocked.

## C# 14 and language-version standards

For .NET 10 projects, use the language version that comes with the target framework — **C# 14**.

- **Never** set `<LangVersion>latest</LangVersion>` — "latest" can differ between developer
  machines and CI.
- Prefer the framework default (omit `<LangVersion>` entirely) unless the solution has an
  explicit, reviewed requirement for a different version.
- **Never** use `preview` language features in production code without explicit architecture
  approval and an upgrade/rollback plan.
- Use C# 14 features when they improve readability and maintainability — not for novelty.
  Selectively usable examples: field-backed properties (`field` keyword), null-conditional
  assignment (`customer?.Order = order;`), extension members, and the additional implicit
  `Span<T>` / `ReadOnlySpan<T>` conversions.

```xml
<PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
    <Nullable>enable</Nullable>
    <ImplicitUsings>enable</ImplicitUsings>
    <EnforceCodeStyleInBuild>true</EnforceCodeStyleInBuild>
</PropertyGroup>
```

(The full mandatory project settings, including `WarningsAsErrors` and `AnalysisLevel`, are in
`mvc-linting-formatting`.)

## ASP.NET Core 10 migration review items

When upgrading an existing application to ASP.NET Core 10, explicitly check the framework's
documented breaking changes and obsoletions — **a successful compile does not mean the migration
is behaviourally complete.** The `/mvc-upgrade-net10` command walks through all of these.

- [ ] Review the ASP.NET Core 10 breaking-changes list before upgrading.
- [ ] **No Razor runtime compilation** for new work (`AddRazorRuntimeCompilation()` is obsolete
      in ASP.NET Core 10). Use build-time compilation and Hot Reload during development.
- [ ] **No obsolete `WebHostBuilder` / `IWebHost` APIs** (`new WebHostBuilder()`,
      `WebHost.CreateDefaultBuilder`) — use `WebApplication` / `WebApplicationBuilder`.
      (`IWebHostBuilder` in `WebApplicationFactory.ConfigureWebHost` for tests is fine.)
- [ ] **No deprecated `WithOpenApi`** — use the current OpenAPI metadata/transformer APIs
      (see `mvc-middleware-pipeline`).
- [ ] Review authentication behaviour for API endpoints, especially **cookie redirect
      behaviour** (API endpoints should return 401/403, not redirect to a login page) and
      authorization metadata.
- [ ] Align package versions with the new major version (EF Core packages all on the same major
      — see `mvc-efcore-data-access`; CPM in `mvc-linting-formatting`).
- [ ] Run the **full unit, integration, security, and performance test suites** after the upgrade.
- [ ] Review the new warnings produced by the upgrade **rather than suppressing them** as part of
      the migration.

## Official reference sources

Claude should prefer these Microsoft sources when it needs to confirm current platform details:

- .NET support policy — https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core
- What's new in .NET 10 — https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-10/overview
- What's new in C# 14 — https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-14
- C# language versioning — https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/language-versioning
- What's new in EF Core 10 — https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-10.0/whatsnew
- ASP.NET Core 10 release notes — https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0
- ASP.NET Core Problem Details — https://learn.microsoft.com/en-us/aspnet/core/fundamentals/error-handling-api?view=aspnetcore-10.0
- ASP.NET Core OpenAPI — https://learn.microsoft.com/en-us/aspnet/core/fundamentals/openapi/overview?view=aspnetcore-10.0
- ASP.NET Core rate limiting — https://learn.microsoft.com/en-us/aspnet/core/performance/rate-limit?view=aspnetcore-10.0
- .NET code analysis — https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/overview?tabs=net-10
- EF Core efficient querying — https://learn.microsoft.com/en-us/ef/core/performance/efficient-querying
- .NET HTTP resilience — https://learn.microsoft.com/en-us/dotnet/core/resilience/http-resilience

## Review checklist

- [ ] New projects target `net10.0` (or carry a documented `framework-exception`).
- [ ] No project targets .NET 6/7 or older; .NET 8/9 projects have an upgrade plan.
- [ ] No `<LangVersion>latest</LangVersion>` or `preview`.
- [ ] Upgrades: breaking changes reviewed, no obsolete APIs introduced, full test suites run,
      new warnings fixed rather than suppressed.
