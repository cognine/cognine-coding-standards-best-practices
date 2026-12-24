---
name: mvc-approved-libraries
description: Cognine's approved NuGet list for ASP.NET Core MVC with minimum versions and owning layer (AutoMapper, FluentValidation, EF Core SqlServer, Identity EF Core, Serilog, JwtBearer, Swashbuckle, Http.Resilience, StackExchange.Redis, Testcontainers), the prohibited list (EF 6, log4net, NLog, WebClient/HttpWebRequest, Newtonsoft.Json by default), version alignment with the target .NET major (all EF Core packages on one major), OpenAPI and OpenTelemetry companion packages, and dependency upgrades as security work. Use whenever adding a NuGet package, choosing a library, editing a .csproj or Directory.Packages.props, or reviewing dependencies. Complements the approved-libraries hook.
---

# Cognine ASP.NET Core MVC — Approved Libraries

Using the same libraries everywhere shrinks the set of dependencies the organisation must
understand and monitor for vulnerabilities. **Any library not on this list must go through a
security and licence review before adoption.**

A companion hook (`hooks/scripts/check_approved_libraries.py`) blocks prohibited packages and
approved packages pinned below their minimum version, and prints a review note for anything
unlisted.

## Approved packages

| Package | Min version | Layer | Purpose |
|---|---|---|---|
| `AutoMapper.Extensions.Microsoft.DependencyInjection` | ≥ 12.0 | Application | Entity ↔ DTO / ViewModel mapping with profile-based configuration |
| `FluentValidation.DependencyInjectionExtensions` | ≥ 11.0 | Application | Expressive, testable validation rules co-located with DTOs |
| `Microsoft.EntityFrameworkCore.SqlServer` | ≥ 8.0 | Infrastructure | EF Core ORM with SQL Server provider and migrations |
| `Microsoft.AspNetCore.Identity.EntityFrameworkCore` | ≥ 8.0 | Infrastructure | Cookie-based auth with role management and EF Core storage |
| `Serilog.AspNetCore` | ≥ 8.0 | Web | Structured logging — replaces the default ILogger sink |
| `Serilog.Enrichers.CorrelationId` | ≥ 3.0 | Web | Auto-enriches all log entries with `X-Correlation-Id` |
| `Microsoft.AspNetCore.Authentication.JwtBearer` | ≥ 8.0 | Web | JWT Bearer auth — when exposing API endpoints or supporting SPAs |
| `Swashbuckle.AspNetCore` | ≥ 6.6 | Web | OpenAPI / Swagger UI for any API controller endpoints |
| `Microsoft.Extensions.Http.Resilience` | ≥ 8.0 | Infrastructure | Retry, circuit breaker, timeout for outbound HTTP |
| `StackExchange.Redis` | ≥ 2.7 | Infrastructure | Distributed cache via `IDistributedCache` — required for horizontal scaling |
| `Testcontainers.MsSql` | ≥ 3.8 | Tests | Real SQL Server in Docker for integration tests |

### Respect the layer column

The "Layer" column is part of the approval. EF Core and Identity packages go in
**Infrastructure** only (never Domain or Application); AutoMapper/FluentValidation go in
**Application** (Web may also use AutoMapper for ViewModel ↔ DTO); Serilog/JwtBearer/
Swashbuckle go in **Web**. Domain has no package references at all (see
`mvc-project-structure`).

### Also referenced by the standard (treated as approved companions)

These appear in the standard's own code samples or tooling sections and don't need a separate
review: the base `AutoMapper`, `FluentValidation`, `Microsoft.EntityFrameworkCore` (+ `.Tools`,
`.Design`), test stack (`xunit`, `MSTest`, `Moq`, `FluentAssertions`,
`Microsoft.AspNetCore.Mvc.Testing`, `NetArchTest.Rules`, `coverlet.collector`), analysers
(`StyleCop.Analyzers`, `Roslynator.Analyzers`, `Microsoft.CodeAnalysis.NetAnalyzers`), health
checks (`Microsoft.Extensions.Diagnostics.HealthChecks.EntityFrameworkCore`,
`AspNetCore.HealthChecks.UI.Client`, `AspNetCore.HealthChecks.Uris`), Serilog companions
(`Serilog.Sinks.ApplicationInsights`, `Serilog.Enrichers.Environment`,
`Serilog.Formatting.Compact`), Key Vault (`Azure.Identity`,
`Azure.Extensions.AspNetCore.Configuration.Secrets`), built-in OpenAPI
(`Microsoft.AspNetCore.OpenApi`), and OpenTelemetry (`OpenTelemetry.Extensions.Hosting`,
`OpenTelemetry.Instrumentation.AspNetCore`, `OpenTelemetry.Instrumentation.Http`,
`OpenTelemetry.Instrumentation.Runtime`, `OpenTelemetry.Exporter.OpenTelemetryProtocol`,
`Azure.Monitor.OpenTelemetry.AspNetCore`). Rate limiting is part of the ASP.NET Core framework
and needs no package.

## Version alignment (.NET 10)

The minimums above are floors. For .NET 10 projects:

- Keep package versions **aligned with the target .NET major** where applicable —
  `Microsoft.EntityFrameworkCore.*`, `Microsoft.AspNetCore.*` and `Microsoft.Extensions.*`
  packages on **10.x**.
- **All `Microsoft.EntityFrameworkCore*` packages must share one major version.** The hook blocks
  a `Directory.Packages.props` / `.csproj` that mixes EF Core majors.
- For new API projects, prefer the built-in `Microsoft.AspNetCore.OpenApi` (`AddOpenApi()`);
  `Swashbuckle.AspNetCore` remains approved, with its UI exposure controlled in production.

## Dependency upgrades are security work

Review vulnerable-package alerts (`dotnet list package --vulnerable --include-transitive`) and
upgrade supported packages promptly. A version bump that fixes a CVE is not "chore" work to
postpone.

## PROHIBITED

| Do NOT use | Use instead |
|---|---|
| `EntityFramework` 6.x | EF Core 8 (`Microsoft.EntityFrameworkCore.SqlServer`) |
| `log4net`, `NLog` (and their ASP.NET integrations) | Serilog (`Serilog.AspNetCore`) |
| `WebClient`, `HttpWebRequest` (APIs, not packages) | `IHttpClientFactory` with typed clients (+ `Microsoft.Extensions.Http.Resilience`) |
| `Newtonsoft.Json` **by default** | `System.Text.Json` — add Newtonsoft **only** if an explicit third-party dependency requires it |

### The Newtonsoft exception

If a third-party library genuinely requires Newtonsoft.Json, confirm that with the user,
then either:
- prefix the CLI command: `NEWTONSOFT_JUSTIFIED=1 dotnet add package Newtonsoft.Json`, or
- put a justification comment next to the reference in the `.csproj` /
  `Directory.Packages.props`:
  `<!-- newtonsoft-justified: required by Vendor.Sdk 4.x -->`

The hook accepts either. Never add it "because it's familiar".

## Before adding any other package

1. Check whether something on the approved list (or the .NET BCL) already covers it.
2. If not, tell the user it requires a **security and licence review** before adoption — do
   not silently add it. The hook will also print a note.
3. Add the version **once** in `Directory.Packages.props`, not in the `.csproj`
   (Central Package Management — see `mvc-linting-formatting`).
