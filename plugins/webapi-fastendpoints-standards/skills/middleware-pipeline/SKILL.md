---
name: middleware-pipeline
description: Use when writing or reviewing Program.cs / the middleware pipeline for an ASP.NET Core Web API or FastEndpoints project, or implementing correlation-id propagation. Ordering mistakes here cause authentication failures or unhandled exceptions leaking to clients, so treat this as load-bearing, not stylistic.
---

# Middleware Pipeline

## Program.cs — canonical ordering

Order is not optional. A companion hook flags common ordering mistakes
after a `Program.cs` write, but treat that as a safety net, not a
substitute for getting it right the first time. The canonical order:

1. **Configuration** — appsettings, user-secrets (non-production), Key
   Vault.
2. **Services** — `AddApplication()`, `AddInfrastructure()`,
   `AddControllers()`/`AddFastEndpoints()` (pick one), versioning, auth,
   caching, rate limiting, health checks, Swagger.
3. **Build** the app.
4. **Middleware pipeline**, in this order:
   1. Exception handling (`UseDeveloperExceptionPage` in dev, or a custom
      `ExceptionHandlingMiddleware` otherwise) — **first**, so it wraps
      everything below it.
   2. Observability — correlation id, request logging.
   3. `UseHsts()` / `UseHttpsRedirection()`.
   4. `UseRouting()`.
   5. `UseResponseCaching()` / `UseOutputCache()` / `UseRateLimiter()`.
   6. `UseAuthentication()` — must precede `UseAuthorization()`.
   7. `UseAuthorization()`.
   8. Endpoint mapping — `MapControllers()` or `UseFastEndpoints()` (pick
      one, matching the project's chosen style), plus health check
      endpoints.
   9. `UseSwaggerUI()` in development.
5. `app.Run()`.

The two failure modes worth calling out explicitly: putting
`UseAuthorization()` before `UseAuthentication()` silently breaks role
checks, and putting `UseRouting()` after either of them breaks routing
data that auth depends on.

## Correlation id middleware

Every request should carry a correlation id, propagated from an upstream
caller if present, generated otherwise, echoed back in the response, and
pushed into the structured-logging context for the lifetime of the
request:

```csharp
public class CorrelationIdMiddleware(RequestDelegate next)
{
    private const string Header = "X-Correlation-Id";

    public async Task InvokeAsync(HttpContext ctx)
    {
        var id = ctx.Request.Headers[Header].FirstOrDefault() ?? Guid.NewGuid().ToString("N");
        ctx.Items[Header] = id;
        ctx.Response.Headers[Header] = id;
        using (LogContext.PushProperty("CorrelationId", id))
            await next(ctx);
    }
}
```

This correlation id is what ties a user's bug report to the exact request
in the logs — treat dropping it (e.g. a middleware that swallows the
incoming header instead of preserving it) as a regression.

## Review checklist

- Is exception-handling middleware registered before everything else?
- Does `UseRouting()` precede `UseAuthentication()`, which precedes
  `UseAuthorization()`, which precedes endpoint mapping?
- Does the correlation id middleware preserve an incoming
  `X-Correlation-Id` header rather than always generating a new one?
