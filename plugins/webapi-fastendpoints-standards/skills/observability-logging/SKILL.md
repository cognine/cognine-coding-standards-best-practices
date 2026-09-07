---
name: observability-logging
description: Use when adding health check endpoints or writing/reviewing logging calls (ILogger usage, Serilog configuration) in a Web API or FastEndpoints project. A companion hook blocks the two mechanical logging anti-patterns (string interpolation and static Log.* calls); this skill covers health checks and the rest of the logging setup.
---

# Health Checks & Observability

## Health check endpoints

Expose two distinct health endpoints with different meanings:

- `/health/live` — "is the process running" (load balancer probe). No
  dependency checks — `Predicate = _ => false`.
- `/health/ready` — "are all dependencies available" (readiness probe for
  orchestrators). Runs checks tagged `"ready"`: database connectivity,
  Redis, downstream APIs, disk space.

```csharp
builder.Services.AddHealthChecks()
    .AddDbContextCheck<HRDbContext>(name: "database", tags: ["ready"])
    .AddRedis(config["Redis:ConnectionString"]!, name: "cache", tags: ["ready"])
    .AddUrlGroup(new Uri(config["ExternalApi:Url"]!), name: "ext-api", tags: ["ready"]);

app.MapHealthChecks("/health/live", new HealthCheckOptions { Predicate = _ => false }).AllowAnonymous();
app.MapHealthChecks("/health/ready", new HealthCheckOptions
    { Predicate = hc => hc.Tags.Contains("ready") }).AllowAnonymous();
```

Both are explicitly `[AllowAnonymous]` — they're a deliberate opt-out from
the secure-by-default `FallbackPolicy` (see `security-practices`), not an
oversight.

## Structured logging with Serilog

Configure enrichment once, in `Program.cs`, so every log line automatically
carries correlation id, machine name, and environment:

```csharp
builder.Host.UseSerilog((ctx, cfg) => cfg
    .ReadFrom.Configuration(ctx.Configuration)
    .Enrich.FromLogContext()   // picks up CorrelationId pushed by the middleware
    .Enrich.WithMachineName()
    .Enrich.WithEnvironmentName()
    .WriteTo.Console(new RenderedCompactJsonFormatter())
    .WriteTo.ApplicationInsights(ctx.Configuration["ApplicationInsights:ConnectionString"], TelemetryConverter.Traces));
```

In services, always take an injected `ILogger<T>` — never the static
`Log.Logger`/`Log.Information(...)` API. (A `Log.Logger = ...` bootstrap
assignment at the very top of `Program.cs`, before the host is built, is
the one standard exception — that's Serilog's two-stage initialization
pattern for capturing host-startup failures, not application logging.)

**Always pass named structured properties as separate arguments — never
build the message with string interpolation or concatenation.** This
isn't a style preference: interpolating the values into the template
string destroys the structured fields that make the logs searchable in
Application Insights / Seq. A pre-write hook blocks both `logger.LogX($"...")`
and `logger.LogX("..." + x)`, and blocks static `Log.X(...)` calls outside
`Program.cs`.

```csharp
// Correct — searchable structured properties
logger.LogInformation("Creating employee {Email} in department {DeptId} by user {UserId}",
    dto.Email, dto.DepartmentId, _currentUser.UserId);

// Wrong — blocked by hook, loses structured properties
logger.LogInformation($"Creating employee {dto.Email}");
```

## Review checklist

- Do `/health/live` and `/health/ready` mean different things (process-up
  vs dependencies-up), not the same check duplicated twice?
- Is every service logging via an injected `ILogger<T>`?
- Do log calls use named placeholders (`{Email}`) with separate arguments,
  never interpolated/concatenated strings?
