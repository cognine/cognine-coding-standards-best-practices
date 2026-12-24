---
name: mvc-middleware-pipeline
description: Cognine's ASP.NET Core MVC middleware and pipeline standards: the mandatory middleware order (ExceptionHandling, CorrelationId, RequestLogging, HSTS/HTTPS, StaticFiles, CookiePolicy, Routing, ResponseCaching, Authentication, Authorization, controllers), the canonical two-phase Program.cs, ExceptionHandling / CorrelationId / RequestLogging middleware, global MVC filters (ValidateModelFilter 422, AuditActionFilter), API errors via the Problem Details service (AddProblemDetails, UseExceptionHandler, IExceptionHandler, trace id, no leaked internals), and OpenAPI via AddOpenApi with controlled exposure and no deprecated WithOpenApi. Use whenever editing Program.cs, adding middleware or filters, configuring API errors or OpenAPI, or debugging unexpected 401/403. Complements the pipeline-order hook.
---

# Cognine ASP.NET Core MVC — Middleware & Pipeline Standards

A companion hook (`hooks/scripts/check_pipeline_order.py`) blocks any write to `Program.cs`
whose `app.Use...` calls are out of the order below.

## Pipeline order — request flows down, response flows back up

| # | Middleware | Responsibility |
|---|---|---|
| 1 | `ExceptionHandlingMiddleware` | Catches ALL unhandled exceptions → ProblemDetails |
| 2 | `CorrelationIdMiddleware` | Injects `X-Correlation-Id` header into request & response |
| 3 | `RequestLoggingMiddleware` | Structured Serilog log: method, path, status, duration |
| 4 | `UseHsts` / `UseHttpsRedirection` | Enforces HTTPS — first real security gate |
| 5 | `UseStaticFiles` | Serves wwwroot assets — **short-circuits** here if matched |
| 6 | `UseCookiePolicy` | GDPR cookie consent enforcement |
| 7 | `UseRouting` | Matches URL to endpoint — **must precede auth** |
| 8 | `UseResponseCaching` | Cache-Control header honoured |
| 9 | `UseAuthentication` | Validates JWT / cookie — populates `HttpContext.User` |
| 10 | `UseAuthorization` | Checks `[Authorize]` policies — **must follow Authentication** |
| 11 | MVC controller action | `ValidateModelFilter` → `AuditActionFilter` → handler |

> **CRITICAL:** `UseRouting()` MUST be called before `UseAuthentication()` and
> `UseAuthorization()`. `UseAuthentication()` MUST come before `UseAuthorization()`.
> Reversing either produces silent failures where every authenticated request returns 401 or
> 403 with no obvious error in the logs.

Two additions for .NET 10 solutions (both enforced by the pipeline-order hook when present):

- **API projects** using the framework Problem Details pipeline call `UseExceptionHandler()` and
  `UseStatusCodePages()` **first**, alongside/instead of `ExceptionHandlingMiddleware` (see
  *API error handling* below).
- **`UseRateLimiter()`** goes **after `UseRouting()`** (and after `UseAuthentication()` when a
  policy partitions by the signed-in user) — see `mvc-rate-limiting`.

The security-headers middleware (see `mvc-security-practices`) is added
**before `UseRouting`**.

## Program.cs — canonical bootstrap

Two phases that must not be mixed: **(1) register services** on `builder.Services`, then
`builder.Build()`, then **(2) configure the pipeline** with `app.Use...`.

```csharp
// Program.cs — ASP.NET Core MVC 10 (.NET 10 LTS) — Clean Architecture
// Generic bootstrap applicable to all MVC projects

var builder = WebApplication.CreateBuilder(args);

// ── 1. CONFIGURATION ──────────────────────────────────────────────
builder.Configuration
    .AddJsonFile("appsettings.json")
    .AddJsonFile($"appsettings.{builder.Environment.EnvironmentName}.json", optional: true)
    .AddEnvironmentVariables();

// ── 2. REGISTER SERVICES (DI CONTAINER) ───────────────────────────
builder.Services
    .AddApplication()                              // Services, Validators, AutoMapper
    .AddInfrastructure(builder.Configuration);     // EF, Repos, Identity

builder.Services.AddControllersWithViews(options =>
{
    options.Filters.Add<ValidateModelFilter>();    // Auto-422 on invalid model
    options.Filters.Add<AuditActionFilter>();      // Logs mutating requests
});

builder.Services.AddAuthentication("Cookies")
    .AddCookie(options => {
        options.LoginPath      = "/Account/Login";
        options.ExpireTimeSpan = TimeSpan.FromMinutes(60);
    });

builder.Services.AddAuthorization(options =>
{
    options.FallbackPolicy = new AuthorizationPolicyBuilder()
        .RequireAuthenticatedUser().Build();       // Secure by default
});

builder.Services.AddResponseCaching();
builder.Services.AddResponseCompression();
builder.Services.AddHealthChecks()
    .AddDbContextCheck<HRDbContext>();

var app = builder.Build();

// ── 3. MIDDLEWARE PIPELINE (ORDER IS CRITICAL — see the order table) ────
app.UseMiddleware<ExceptionHandlingMiddleware>();  // 1. Outermost — catches everything below
app.UseMiddleware<CorrelationIdMiddleware>();      // 2. Every log entry gets the ID
app.UseMiddleware<RequestLoggingMiddleware>();     // 3. One structured entry per request

app.UseHsts();                                     // 4. Security transport
app.UseHttpsRedirection();

// Security headers — before UseRouting
app.Use(async (ctx, next) =>
{
    var h = ctx.Response.Headers;
    h.Append("X-Frame-Options",        "SAMEORIGIN");
    h.Append("X-Content-Type-Options", "nosniff");
    h.Append("Referrer-Policy",        "strict-origin-when-cross-origin");
    h.Append("Permissions-Policy",     "camera=(), microphone=(), geolocation=()");
    h.Remove("Server");
    h.Remove("X-Powered-By");
    await next();
});

app.UseStaticFiles();                              // 5. Short-circuits for wwwroot assets
app.UseCookiePolicy();                             // 6. GDPR consent
app.UseRouting();                                  // 7. MUST precede auth
app.UseResponseCaching();                          // 8.
app.UseAuthentication();                           // 9. MUST precede Authorization
app.UseAuthorization();                            // 10.

// Health probes — see mvc-health-observability
app.MapHealthChecks("/health/live",  new HealthCheckOptions { Predicate = _ => false });
app.MapHealthChecks("/health/ready", new HealthCheckOptions
{
    Predicate      = hc => hc.Tags.Contains("ready"),
    ResponseWriter = UIResponseWriter.WriteHealthCheckUIResponse
});

app.MapControllerRoute(                            // 11. MVC endpoints
    name: "default",
    pattern: "{controller=Home}/{action=Index}/{id?}");

app.Run();

// Exposes Program to WebApplicationFactory<Program> in integration tests
public partial class Program { }
```

> Keep the pipeline order exactly as in the order table above. The full security-hardened
> cookie options are in `mvc-security-practices`.

## ExceptionHandlingMiddleware

Wraps the whole pipeline in try/catch, logs full detail server-side, and returns a clean
RFC 7807 `ProblemDetails`. Known domain exceptions get descriptive messages; **unexpected
exceptions (500) never expose their internal details**.

```csharp
// Web/Middleware/ExceptionHandlingMiddleware.cs
public class ExceptionHandlingMiddleware(
    RequestDelegate next,
    ILogger<ExceptionHandlingMiddleware> logger)
{
    public async Task InvokeAsync(HttpContext ctx)
    {
        try { await next(ctx); }
        catch (Exception ex)
        {
            // Log full exception detail here — the client only gets a safe summary
            logger.LogError(ex,
                "Unhandled exception on {Method} {Path}",
                ctx.Request.Method, ctx.Request.Path);
            await HandleAsync(ctx, ex);
        }
    }

    private static async Task HandleAsync(HttpContext ctx, Exception ex)
    {
        // Map exception types to HTTP status codes and safe titles
        var (status, title) = ex switch
        {
            NotFoundException           => (404, "Resource not found"),
            DomainException             => (409, "Business rule violation"),
            UnauthorizedAccessException => (401, "Unauthorised"),
            _                           => (500, "An unexpected error occurred")
        };

        ctx.Response.StatusCode  = status;
        ctx.Response.ContentType = "application/problem+json";

        await ctx.Response.WriteAsJsonAsync(new ProblemDetails
        {
            Title    = title,
            Status   = status,
            // Only expose the message for known, safe exceptions — never for 500s
            Detail   = status < 500 ? ex.Message : null,
            Instance = ctx.Request.Path
        });
    }
}
```

Order the `switch` arms from most-derived to least-derived exception type
(`NotFoundException` before `DomainException` if it derives from it).

## CorrelationIdMiddleware

Preserves an upstream `X-Correlation-Id` or generates a new compact GUID, echoes it in the
response, and pushes it into Serilog's `LogContext` so every log entry in the request carries
it.

```csharp
// Web/Middleware/CorrelationIdMiddleware.cs
public class CorrelationIdMiddleware(RequestDelegate next)
{
    private const string Header = "X-Correlation-Id";

    public async Task InvokeAsync(HttpContext ctx)
    {
        // Preserve upstream ID, or generate a new compact GUID for this request
        var id = ctx.Request.Headers[Header].FirstOrDefault()
                 ?? Guid.NewGuid().ToString("N");

        ctx.Items[Header]            = id;  // Available to all downstream middleware
        ctx.Response.Headers[Header] = id;  // Echo back to caller

        // PushProperty enriches every Serilog log entry in this request's scope
        using (LogContext.PushProperty("CorrelationId", id))
            await next(ctx);
    }
}
```

## RequestLoggingMiddleware

One structured entry per request (method, path, status, elapsed ms, user) — including
requests that never reach a controller. **5xx responses log at Error** so they alert
automatically in Application Insights / Seq.

```csharp
// Web/Middleware/RequestLoggingMiddleware.cs
public class RequestLoggingMiddleware(
    RequestDelegate next,
    ILogger<RequestLoggingMiddleware> logger)
{
    public async Task InvokeAsync(HttpContext ctx)
    {
        var sw = Stopwatch.StartNew();
        try   { await next(ctx); }
        finally
        {
            sw.Stop();
            // Use Error level for 5xx so these appear as alerts in monitoring tools
            var level = ctx.Response.StatusCode >= 500
                ? LogLevel.Error : LogLevel.Information;

            logger.Log(level,
                "HTTP {Method} {Path} responded {StatusCode} in {ElapsedMs}ms User:{User}",
                ctx.Request.Method, ctx.Request.Path,
                ctx.Response.StatusCode, sw.ElapsedMilliseconds,
                ctx.User?.Identity?.Name ?? "Anonymous");
        }
    }
}
```

> This uses `Microsoft.Extensions.Logging.ILogger<T>` (the standard DI convention) with
> `LogLevel` + `logger.Log(...)`. If Serilog's own `ILogger` is injected instead, the
> equivalent is `LogEventLevel` + `logger.Write(...)` — same behaviour.

## MVC filters — registered globally

Register filters in `AddControllersWithViews(options => options.Filters.Add<...>())` so no
action repeats the logic.

```csharp
// Web/Filters/ValidateModelFilter.cs
// Registered globally — eliminates manual ModelState.IsValid checks in every action.
public class ValidateModelFilter : IActionFilter
{
    public void OnActionExecuting(ActionExecutingContext ctx)
    {
        if (!ctx.ModelState.IsValid)
            // Returns HTTP 422 Unprocessable Entity with a structured validation response
            ctx.Result = new UnprocessableEntityObjectResult(
                new ValidationProblemDetails(ctx.ModelState));
    }
    public void OnActionExecuted(ActionExecutedContext ctx) { }
}

// Web/Filters/AuditActionFilter.cs
// Writes an audit log entry for every state-changing request (not GETs).
public class AuditActionFilter(
    ICurrentUserService currentUser,
    ILogger<AuditActionFilter> logger) : IActionFilter
{
    private static readonly HashSet<string> MutatingMethods =
        ["POST", "PUT", "PATCH", "DELETE"];

    public void OnActionExecuting(ActionExecutingContext ctx)
    {
        if (MutatingMethods.Contains(ctx.HttpContext.Request.Method))
            logger.LogInformation(
                "AUDIT {Method} {Path} User:{User} Args:{@Args}",
                ctx.HttpContext.Request.Method, ctx.HttpContext.Request.Path,
                currentUser.UserId, ctx.ActionArguments);
    }
    public void OnActionExecuted(ActionExecutedContext ctx) { }
}
```

Caution for `AuditActionFilter`: `{@Args}` destructures action arguments — make sure
ViewModels carrying passwords or other sensitive values are excluded or masked (e.g. via a
Serilog destructuring policy), so the audit trail never becomes a secrets leak.

## API error handling with the Problem Details service

For **new API projects** (and API controllers inside an MVC app), align the RFC 7807 approach
with the framework's Problem Details service so client and server errors share one
`application/problem+json` contract.

```csharp
// Program.cs — services
builder.Services.AddProblemDetails(options =>
{
    // Stable trace identifier on every problem response, for support and diagnostics
    options.CustomizeProblemDetails = ctx =>
        ctx.ProblemDetails.Extensions["traceId"] =
            Activity.Current?.Id ?? ctx.HttpContext.TraceIdentifier;
});
builder.Services.AddExceptionHandler<DomainExceptionHandler>();   // maps domain exceptions
builder.Services.AddOpenApi();

var app = builder.Build();

app.UseExceptionHandler();   // framework error-handling pipeline — first
app.UseStatusCodePages();    // ProblemDetails bodies for bare 4xx/5xx status codes
```

```csharp
// Web/Infrastructure/DomainExceptionHandler.cs — same mapping as ExceptionHandlingMiddleware
public sealed class DomainExceptionHandler(IProblemDetailsService problemDetails,
    ILogger<DomainExceptionHandler> logger) : IExceptionHandler
{
    public async ValueTask<bool> TryHandleAsync(
        HttpContext ctx, Exception ex, CancellationToken ct)
    {
        var (status, title) = ex switch
        {
            NotFoundException => (StatusCodes.Status404NotFound, "Resource not found"),
            DomainException   => (StatusCodes.Status409Conflict, "Business rule violation"),
            _                 => (StatusCodes.Status500InternalServerError, "An unexpected error occurred")
        };
        logger.LogError(ex, "Unhandled exception on {Method} {Path}", ctx.Request.Method, ctx.Request.Path);

        ctx.Response.StatusCode = status;
        return await problemDetails.TryWriteAsync(new ProblemDetailsContext
        {
            HttpContext = ctx,
            Exception   = ex,
            ProblemDetails = new ProblemDetails
            {
                Title  = title,
                Status = status,
                // Safe message for known domain errors only — never for 500s
                Detail = status < 500 ? ex.Message : null,
                Type   = $"https://httpstatuses.io/{status}"
            }
        });
    }
}
```

Rules:

- **Never** return raw exception messages (for unexpected errors), stack traces, database
  errors, connection strings, tokens, or implementation details to clients — not in
  ProblemDetails, not in `Content(...)`, not in `BadRequest(ex.Message)`. The security hook blocks
  the obvious forms (`ex.StackTrace`, `ex.ToString()`, exception text returned from controllers).
- Each problem response has a stable **type / title / status** and a **trace or correlation id**.
- The existing `ExceptionHandlingMiddleware` remains valid for MVC; don't register two different
  mappings for the same exception types.

## OpenAPI

- Generate and maintain OpenAPI for API endpoints. On .NET 10 use the built-in
  `builder.Services.AddOpenApi()` + `app.MapOpenApi()` (package `Microsoft.AspNetCore.OpenApi`);
  `Swashbuckle.AspNetCore` remains approved for existing projects.
- **Do not introduce the deprecated `WithOpenApi` extension** — describe endpoints with the
  current metadata attributes (`[EndpointSummary]`, `[EndpointDescription]`,
  `[ProducesResponseType]`) and document transformers (`AddOpenApi(o =>
  o.AddDocumentTransformer(...))`). The platform-baseline hook blocks new `WithOpenApi` usage.
- Keep Swagger / OpenAPI **UI exposure controlled in production**: serve the UI only in
  Development, or behind authorization; publish the contract separately according to the
  application's security policy.

```csharp
if (app.Environment.IsDevelopment())
{
    app.MapOpenApi();                    // contract (JSON) in development
}
else
{
    // "ApiDocs" is a named policy defined in AddAuthorization (e.g. RequireRole("Developer"))
    app.MapOpenApi().RequireAuthorization("ApiDocs");
}
```

## Review checklist

- [ ] `Program.cs` has the two phases separated by `builder.Build()`; nothing registered after build.
- [ ] Pipeline order matches the order table exactly; Routing → Authentication → Authorization.
- [ ] Exception, CorrelationId, RequestLogging middleware are the first three, in that order.
- [ ] 500 responses never include `ex.Message` / stack traces.
- [ ] `ValidateModelFilter` and `AuditActionFilter` registered globally, not per-action.
- [ ] API errors use the agreed ProblemDetails contract with a trace id and no leaked internals.
- [ ] OpenAPI generated for API endpoints; no new `WithOpenApi`; UI exposure controlled in production.
- [ ] `UseRateLimiter()` (if used) after `UseRouting()`.
