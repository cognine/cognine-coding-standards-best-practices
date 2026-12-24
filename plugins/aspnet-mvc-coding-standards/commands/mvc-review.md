---
description: Review the current ASP.NET Core MVC changes against Cognine's MVC Coding Standards (platform baseline, structure, naming, docs, architecture, controllers/ViewModels, middleware/ProblemDetails/OpenAPI, async, EF Core data access, HTTP resilience, rate limiting, libraries, linting/analyzers, branching, testing, security, observability) and report every violation found.
---

Review the current changes (staged + unstaged `git diff`, plus untracked files — or the files
the user points at) against **Cognine's ASP.NET Core MVC Coding Standards & Best Practices
v1.0** in full. Work through each area in order, consulting the matching skill, and report
concrete findings with file/line references — never "looks fine" without actually checking.

1. **Project structure** (`mvc-project-structure`) — every file in the right project and
   folder; `.csproj` references follow Domain ← Application ← Infrastructure, Web → Application
   (+ Infrastructure for DI only); no EF Core / ASP.NET Core in Domain or Application.
2. **Naming** (`mvc-naming-conventions`) — plural `XxxController`, views match actions,
   partials `_Xxx`, `XxxViewModel`/`XxxDto`/`XxxValidator`/`XxxMiddleware`/`XxxFilter`,
   `_camelCase` fields, `UPPER_SNAKE_CASE` constants, `Async` suffixes.
3. **Comments & docs** (`mvc-comments-documentation`) — file header on every `.cs`
   (Modified line updated on significant change), `<summary>` on every public member, "why"
   comments, TODO/FIXME with `[Owner] TICKET-123`, view header on every view.
4. **Architecture** (`mvc-architecture-design`) — SOLID; business logic only in Application
   services; constructor injection only (no `new`/service locator); repository interfaces in
   Domain, implementations in Infrastructure; `AsNoTracking` for read-only; per-layer
   `DependencyInjection.cs` with correct lifetimes; CQRS only if justified (≥3 indicators).
5. **Controllers & ViewModels** (`mvc-controllers-viewmodels`) — thin actions (~15 lines max),
   services only, no entities/DTOs passed to views, annotations on ViewModels, `nameof()` in
   redirects, `CancellationToken` passed through.
6. **Middleware & pipeline** (`mvc-middleware-pipeline`) — `Program.cs` two phases; pipeline
   order exactly per the `mvc-middleware-pipeline` order table; Exception/CorrelationId/RequestLogging middleware present and
   first; 500s never leak details; `ValidateModelFilter` + `AuditActionFilter` global.
7. **Approved libraries** (`mvc-approved-libraries`) — every package approved, at/above minimum
   version, in the right layer; nothing prohibited; unlisted packages flagged for security &
   licence review.
8. **Linting** (`mvc-linting-formatting`) — `.editorconfig` at root; nullable settings and a
   controlled `AnalysisLevel` in every project (or `Directory.Build.props`); CPM with no inline
   versions and versions aligned with the target .NET major; no global or unjustified analyzer
   suppressions (`NoWarn`, `severity = none`, `#pragma`, `SuppressMessage`). If a .NET SDK is
   available run `dotnet build` and `dotnet format --verify-no-changes` and report results.
9. **Testing** (`mvc-unit-testing`) — new/changed service methods have unit tests named
   `MethodName_Scenario_ExpectedResult` with AAA; every business rule tested; bugfixes include
   a regression test; integration tests for new controller endpoints; architecture tests exist;
   coverage floors (85/90/65/50). Run `dotnet test` if possible.
10. **Branching & commits** (`mvc-branching-strategy`) — branch name, commit messages on this
    branch (`git log develop..HEAD --format=%s`), and walk the full PR requirements checklist.
11. **Security** (`mvc-security-practices`) — FallbackPolicy, cookie flags, antiforgery on every
    POST, three-layer validation, no string-built SQL, security headers + HSTS, no secrets in
    any committed file (check `appsettings*.json` explicitly).
12. **Observability** (`mvc-health-observability`) — `/health/live` + `/health/ready` with
    `ready`-tagged checks for each dependency; Serilog configured; no interpolated log messages
    or static `Log.*` outside Program.cs; new services emit OpenTelemetry traces + metrics with W3C
    trace context; no secrets or high-cardinality data in telemetry.
13. **Platform baseline** (`mvc-platform-baseline`) — every project on a supported framework
    (new ones on `net10.0` or with a documented `framework-exception`); no `LangVersion`
    latest/preview; no obsolete ASP.NET Core 10 APIs (`WithOpenApi`, Razor runtime compilation,
    `WebHostBuilder`/`IWebHost`); .NET 8/9 projects have an upgrade plan.
14. **Async & concurrency** (`mvc-async-concurrency`) — `CancellationToken` accepted and
    propagated through all async I/O; no `.Result`/`.Wait()`/`GetAwaiter().GetResult()`,
    `async void`, `Task.Run` around I/O, or fire-and-forget; shared state safe.
15. **EF Core data access** (`mvc-efcore-data-access`) — EF packages on one major; read queries
    projected + `AsNoTracking`; every list query bounded; keyset pagination for large sequential
    data; no lazy loading in request paths; set-based `ExecuteUpdate/Delete`; no `SaveChanges` in
    loops.
16. **Outbound HTTP** (`mvc-http-resilience`) — typed clients, explicit timeouts, retries only for
    transient failures on safe methods, backoff + jitter, circuit breakers, no stacked handlers.
17. **Rate limiting** (`mvc-rate-limiting`) — policies on public/auth/expensive/upload endpoints,
    deliberate partition keys, 429 + Retry-After, `UseRateLimiter` after `UseRouting`.
18. **API errors & OpenAPI** (`mvc-middleware-pipeline`) — ProblemDetails contract with trace id,
    no leaked internals, OpenAPI maintained, UI exposure controlled in production.

Also walk the **Platform & modernisation review** checklist in `mvc-branching-strategy` item by
item.

Finish with:
- A **pass/fail summary table**, one row per area above.
- A prioritised fix list — security and architecture first, then testing, then style.
- A separate table for the platform & modernisation checklist (yes / no / not applicable).
- An explicit list of checklist items you could **not** verify yourself (e.g. "2 peer
  approvals", "SonarLint CRITICAL/HIGH", "coverage vs. baseline in CI") rather than assuming
  they pass.
