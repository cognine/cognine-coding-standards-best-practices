---
name: mvc-health-observability
description: Cognine's ASP.NET Core MVC health check and observability standards: liveness (/health/live) and readiness (/health/ready, ready-tagged checks) endpoints, Serilog via UseSerilog with LogContext CorrelationId and enrichers, structured logging (ILogger injected, named placeholders, never string interpolation, no static Log.Logger in services), and OpenTelemetry traces and metrics with W3C trace context, business-level ActivitySource spans only, and no secrets or high-cardinality data in telemetry. Use whenever adding health checks, configuring logging or OpenTelemetry, writing a log statement or instrumentation, or reviewing observability. Complements the hook that blocks interpolated and static logging.
---

# Cognine ASP.NET Core MVC — Health Checks & Observability

A companion hook (`hooks/scripts/check_mvc_antipatterns.py`) blocks `logger.LogX($"...")`
interpolated messages and static `Log.Information(...)` / `Log.Logger` usage outside
`Program.cs`.

## Health check endpoints

| Endpoint | Probe | Behaviour | Used by |
|---|---|---|---|
| `/health/live` | Liveness | 200 if the process is running — **no dependency checks** | Load balancer |
| `/health/ready` | Readiness | Passes only when **all `ready`-tagged** checks pass (DB, cache, external APIs) | Kubernetes readiness probe |

```csharp
// Program.cs — register health checks with dependency probes
builder.Services.AddHealthChecks()
    // Tags allow filtering — 'ready' tag = required for readiness probe
    .AddDbContextCheck<HRDbContext>(name: "database", tags: ["ready"])
    .AddUrlGroup(new Uri(builder.Configuration["ExternalApi:Url"]!),
                 name: "external-api", tags: ["ready"]);

// Expose two distinct endpoints with different behaviours
app.MapHealthChecks("/health/live", new HealthCheckOptions
{
    // Always returns 200 if the process is running — no dependency checks
    Predicate = _ => false
});
app.MapHealthChecks("/health/ready", new HealthCheckOptions
{
    // Only passes when ALL 'ready'-tagged checks pass
    Predicate      = hc => hc.Tags.Contains("ready"),
    ResponseWriter = UIResponseWriter.WriteHealthCheckUIResponse  // JSON detail
});
```

Every new external dependency (database, Redis, third-party API) gets a `ready`-tagged health
check when it is introduced. Health endpoints are infrastructure probes — mark them
`.AllowAnonymous()` if the FallbackPolicy would otherwise block the probe.

## Structured logging with Serilog

Log entries are structured data, so you can query e.g. "StatusCode = 500 and ElapsedMs > 2000"
in Seq / Application Insights.

```csharp
// Program.cs — configure Serilog as the logging provider
builder.Host.UseSerilog((ctx, cfg) => cfg
    .ReadFrom.Configuration(ctx.Configuration)  // Allows level changes via appsettings
    .Enrich.FromLogContext()                    // Includes CorrelationId from middleware
    .Enrich.WithMachineName()                   // Useful in multi-server environments
    .Enrich.WithEnvironmentName()               // dev / qa / prod in every entry
    .WriteTo.Console(new RenderedCompactJsonFormatter())
    .WriteTo.ApplicationInsights(
        ctx.Configuration["ApplicationInsights:ConnectionString"],
        TelemetryConverter.Traces));
```

### Logging rules

1. **Inject `ILogger<T>` via the constructor** — never use the static `Log.Logger` /
   `Log.Information(...)` in services, controllers, or middleware (only in `Program.cs`
   bootstrap).
2. **Named placeholders, never interpolation** — Serilog captures placeholder values as
   separate searchable properties.
3. Placeholder names are PascalCase and meaningful (`{EmployeeId}`, `{UserId}`), not `{0}`.
4. Use `{@Object}` destructuring deliberately, and never on objects carrying passwords/secrets.
5. Log levels: Information for business events, Warning for recoverable anomalies, Error for
   failures (5xx are auto-elevated by `RequestLoggingMiddleware`).

```csharp
public class EmployeeService(
    IEmployeeRepository repo,
    ICurrentUserService currentUser,
    ILogger<EmployeeService> logger)
{
    public async Task DeleteAsync(int id, CancellationToken ct)
    {
        // ✅ Named structured properties — searchable in Seq and App Insights
        logger.LogInformation(
            "Soft-deleting employee {EmployeeId} requested by user {UserId}",
            id, currentUser.UserId);

        // ❌ String interpolation — loses structure; just a plain text string
        // logger.LogInformation($"Soft-deleting employee {id}");
    }
}
```

## OpenTelemetry — traces, metrics and trace context

The structured logging, Application Insights, and correlation-ID standards above remain valid.
**New services also add distributed tracing and metrics**, so cross-service failures can be
diagnosed without relying only on log searches.

- Use **OpenTelemetry-compatible traces, metrics, and logs** where the platform/monitoring
  architecture supports it.
- Preserve **W3C trace context** (`traceparent`) across HTTP and messaging boundaries
  (`HttpClient` instrumentation does this for HTTP; propagate it explicitly in message headers).
- Keep the **correlation ID** where the organisation requires it, but **don't treat it as a
  replacement** for distributed tracing.
- Create application **`ActivitySource`** instrumentation only for **important business
  operations**; avoid high-cardinality tags (record IDs, emails) and per-record spans that create
  excessive telemetry volume.
- **Never** put passwords, access/refresh tokens, connection strings, or sensitive
  personal/business data into telemetry.
- Measure for production services: **request duration, error rate, dependency duration/failure,
  database performance, queue depth** (where applicable), and **resource saturation**.

```csharp
// Program.cs — services
builder.Services.AddOpenTelemetry()
    .ConfigureResource(r => r.AddService("MyCompany.HR.Web"))
    .WithTracing(t => t
        .AddAspNetCoreInstrumentation()
        .AddHttpClientInstrumentation()
        .AddSource(HrTelemetry.SourceName))          // app-specific business operations
    .WithMetrics(m => m
        .AddAspNetCoreInstrumentation()               // request duration, error rate
        .AddHttpClientInstrumentation()               // dependency duration/failure
        .AddRuntimeInstrumentation())                 // saturation (GC, thread pool)
    .UseAzureMonitor();   // or .UseOtlpExporter() — per the monitoring architecture
```

```csharp
// Application/Telemetry/HrTelemetry.cs
public static class HrTelemetry
{
    public const string SourceName = "MyCompany.HR";
    public static readonly ActivitySource Source = new(SourceName);
}

// In a service — one span per important business operation, low-cardinality tags only
using var activity = HrTelemetry.Source.StartActivity("Payroll.Run");
activity?.SetTag("payroll.period", period.ToString("yyyy-MM"));   // ✅ low cardinality
// ❌ activity?.SetTag("employee.email", email);                  — sensitive + high cardinality
```

(Package names: `OpenTelemetry.Extensions.Hosting`, `OpenTelemetry.Instrumentation.AspNetCore`,
`OpenTelemetry.Instrumentation.Http`, `OpenTelemetry.Instrumentation.Runtime`, and either
`Azure.Monitor.OpenTelemetry.AspNetCore` or `OpenTelemetry.Exporter.OpenTelemetryProtocol`.)

## Observability checklist

- [ ] `/health/live` and `/health/ready` with `ready`-tagged checks per dependency.
- [ ] Structured logging only — named placeholders, `ILogger<T>` injected.
- [ ] New services emit OpenTelemetry traces + metrics; W3C trace context propagated.
- [ ] Custom spans only for important business operations; no high-cardinality or sensitive tags.
- [ ] No secrets or sensitive data in logs or telemetry.
