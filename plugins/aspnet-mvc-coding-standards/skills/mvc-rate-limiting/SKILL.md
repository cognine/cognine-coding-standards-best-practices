---
name: mvc-rate-limiting
description: Cognine's rate-limiting and abuse-protection standards for ASP.NET Core MVC - rate-limit policies are a required design consideration for public APIs, authentication endpoints (login, password reset, registration), expensive search/report operations, file uploads and other abuse-sensitive endpoints; deliberate partition keys (authenticated user, client/app identity, API key, careful IP fallback); consistent 429 responses with Retry-After; load-testing limits before production; rate limiting as one defence layer, not a replacement for auth, validation, WAF/DDoS or quotas. Use this skill whenever adding or reviewing a public API, login/account endpoint, search/report/export action, file upload, or Program.cs rate-limiter configuration.
---

# Cognine ASP.NET Core MVC — Rate Limiting & Abuse Protection

For public APIs and for endpoints that are expensive, sensitive, or easy to abuse, **rate
limiting is a required design consideration**. Use the built-in ASP.NET Core rate limiter
(`Microsoft.AspNetCore.RateLimiting`, part of the framework — no extra package).

## Where a policy is required

Define policies for: **public APIs**, **authentication-related endpoints** (login, password
reset, registration, MFA), **expensive search / report / export** operations, **file uploads**,
and any other abuse-sensitive endpoint.

## Partition key — choose deliberately

Partition by, in order of preference: **authenticated user** → **client/application identity**
→ **API key** → a carefully considered **IP fallback**. IP-only partitioning penalises users
behind shared NAT/proxies, and is only trustworthy when forwarded headers are configured for
known proxies (see `mvc-security-practices`).

## Reference configuration

```csharp
// Program.cs — services phase
builder.Services.AddRateLimiter(options =>
{
    // Consistent 429 for every rejection
    options.RejectionStatusCode = StatusCodes.Status429TooManyRequests;
    options.OnRejected = (context, ct) =>
    {
        if (context.Lease.TryGetMetadata(MetadataName.RetryAfter, out var retryAfter))
            context.HttpContext.Response.Headers.RetryAfter =
                ((int)retryAfter.TotalSeconds).ToString(CultureInfo.InvariantCulture);
        return ValueTask.CompletedTask;
    };

    // Login: per client IP (no user yet), tight window to slow credential stuffing
    options.AddPolicy("auth", ctx => RateLimitPartition.GetFixedWindowLimiter(
        partitionKey: ctx.Connection.RemoteIpAddress?.ToString() ?? "unknown",
        factory: _ => new FixedWindowRateLimiterOptions
        { PermitLimit = 10, Window = TimeSpan.FromMinutes(1), QueueLimit = 0 }));

    // Expensive reports: per authenticated user
    options.AddPolicy("reports", ctx => RateLimitPartition.GetTokenBucketLimiter(
        partitionKey: ctx.User.Identity?.Name ?? ctx.Connection.RemoteIpAddress?.ToString() ?? "anon",
        factory: _ => new TokenBucketRateLimiterOptions
        {
            TokenLimit = 20, TokensPerPeriod = 5,
            ReplenishmentPeriod = TimeSpan.FromMinutes(1), QueueLimit = 0
        }));
});

// Pipeline phase — after UseRouting (required for endpoint-specific policies);
// place after UseAuthentication when a policy partitions by the authenticated user.
app.UseRouting();
app.UseAuthentication();
app.UseRateLimiter();
app.UseAuthorization();
```

```csharp
// Apply to controllers/actions
[EnableRateLimiting("auth")]
[HttpPost, ValidateAntiForgeryToken, AllowAnonymous] // Public: login form
public async Task<IActionResult> Login(LoginViewModel vm, CancellationToken ct) { ... }
```

The pipeline-order hook blocks `UseRateLimiter()` placed **before** `UseRouting()`.

## Rules

- Return a **consistent 429** with **retry information** (`Retry-After`) where appropriate.
- **Load-test limits before production** — too low causes legitimate outages; too high gives no
  protection. Make limits configurable (appsettings) rather than hard-coded where they may need
  tuning.
- Rate limiting is **one layer of defence**: it does not replace authentication, authorization,
  input validation, WAF/DDoS controls, or resource quotas.

## Review checklist

- [ ] Every public / auth / expensive / upload endpoint has a named policy.
- [ ] Partition key chosen deliberately and documented.
- [ ] 429 + Retry-After on rejection.
- [ ] `UseRateLimiter()` after `UseRouting()`; limits load-tested.
