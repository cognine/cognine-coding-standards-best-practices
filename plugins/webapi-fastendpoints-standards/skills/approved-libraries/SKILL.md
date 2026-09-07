---
name: approved-libraries
description: Use when adding a NuGet package to a Web API or FastEndpoints project, or reviewing a .csproj / dependency change. A companion hook mechanically checks minimum versions and one forbidden combination; this skill covers the fuller reasoning and the rest of the approved list.
---

# Approved Libraries

This is a curated list of the notable, standards-relevant package choices
— it is not an exhaustive allowlist of every legal NuGet package (common
tooling like xUnit, Moq, FluentAssertions, and EF Core is fine and isn't
repeated here).

| Package | Minimum version | Purpose |
|---|---|---|
| FastEndpoints | ≥ 5.0 | REPR pattern endpoint framework |
| FastEndpoints.Swagger | ≥ 5.0 | OpenAPI integration for FastEndpoints |
| Asp.Versioning.Mvc | ≥ 8.0 | API versioning |
| FluentValidation.AspNetCore | ≥ 11 | Request/DTO validation with DI |
| AutoMapper.Extensions.Microsoft.DependencyInjection | ≥ 12 | Request → DTO → Response mapping |
| Serilog.AspNetCore | ≥ 8.0 | Structured request logging |
| Serilog.Enrichers.CorrelationId | ≥ 3.0 | Auto-enrich logs with correlation id |
| Microsoft.AspNetCore.Authentication.JwtBearer | match SDK | JWT auth |
| Swashbuckle.AspNetCore | ≥ 6.6 | OpenAPI + Swagger UI for traditional controllers |
| Microsoft.AspNetCore.OutputCaching | match SDK | Server-controlled output caching |
| StackExchange.Redis | ≥ 2.7 | Distributed cache |
| Polly | ≥ 8.0 | Retry/circuit breaker for outbound HTTP |
| Microsoft.AspNetCore.Diagnostics.HealthChecks | match SDK | Health check endpoints |
| Testcontainers.MsSql | ≥ 3.8 | Real SQL Server in Docker for integration tests |
| NetArchTest.Rules | ≥ 1.3 | Architecture dependency-rule enforcement |

## Hard rule: don't mix OpenAPI generators

Never reference both `Swashbuckle.AspNetCore` and `FastEndpoints.Swagger`
in the same project — pick the one that matches the project's chosen API
style (see `architecture-and-structure`). A pre-write hook blocks this
combination and blocks any of the above packages pinned below its listed
minimum; treat a hook block here as a real standards violation, not a
false positive to work around.

## Choosing an unlisted package

If a package isn't in this table, that's not itself a violation — a
companion hook will surface a non-blocking reminder to confirm the
choice. Use ordinary judgement: prefer packages already used elsewhere in
the solution, check for an already-approved alternative before adding a
new one, and avoid redundant packages that duplicate something already on
the list (e.g. don't add a second HTTP resilience library alongside
Polly).
