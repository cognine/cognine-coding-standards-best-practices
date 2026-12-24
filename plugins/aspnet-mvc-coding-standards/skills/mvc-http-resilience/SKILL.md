---
name: mvc-http-resilience
description: Cognine's outbound HTTP and resilience standards for ASP.NET Core MVC - IHttpClientFactory typed/named clients only (never new HttpClient per request), explicit timeouts and resilience via Microsoft.Extensions.Http.Resilience, retries only for transient failures on safe/idempotent operations (never blind retries of POST/PUT/PATCH/DELETE), exponential backoff with jitter, circuit breakers and concurrency limits for critical dependencies, no stacked resilience handlers without review, CancellationToken propagated to outbound calls, and dependency logging without secrets. Use this skill whenever calling an external API or service, registering an HttpClient, configuring retries/timeouts/circuit breakers, or reviewing integration code.
---

# Cognine ASP.NET Core MVC — Outbound HTTP & Resilience

`IHttpClientFactory` and `Microsoft.Extensions.Http.Resilience` are already the approved
approach; these rules strengthen it for new integrations. (`check_mvc_antipatterns.py` already
blocks `new HttpClient(...)`, `WebClient`, and `HttpWebRequest` outside tests.)

## Rules

- Use **`IHttpClientFactory` with typed or named clients** — never create and dispose
  `HttpClient` per request.
- Configure an **explicit timeout and resilience behaviour** for every external dependency. An
  external call must never be allowed to consume the whole request timeout by default.
- **Retry only transient failures** (5xx, 408, 429, network errors), and only where the
  operation is **safe to retry or idempotent**.
- **Never blindly retry POST / PUT / PATCH / DELETE** that can create duplicate side effects.
  Make the operation idempotent (e.g. an idempotency key header) or explicitly disable retries
  for unsafe methods.
- Use **exponential backoff with jitter**, plus **circuit breaking** and **concurrency limits**
  for critical dependencies.
- **Don't stack** multiple independent resilience handlers/policies without reviewing their
  combined retry × timeout behaviour (3 retries × 3 retries = 9 calls, and nested timeouts
  interact).
- **Propagate the incoming request `CancellationToken`** to every outbound call.
- **Log** dependency name, operation, outcome, duration, and correlation/trace context — never
  secrets, tokens, or sensitive payloads.

## Reference registration

```csharp
// Infrastructure/DependencyInjection.cs
services.AddHttpClient<IPayrollGatewayClient, PayrollGatewayClient>(client =>
{
    client.BaseAddress = new Uri(config["PayrollGateway:BaseUrl"]!);
})
.AddResilienceHandler("payroll-gateway", builder =>
{
    // Overall budget for one logical call, including all retries
    builder.AddTimeout(TimeSpan.FromSeconds(10));

    var retry = new HttpRetryStrategyOptions
    {
        MaxRetryAttempts = 3,
        BackoffType      = DelayBackoffType.Exponential,
        UseJitter        = true            // transient failures only (the default predicate)
    };
    // Never duplicate a POST/PUT/PATCH/DELETE side effect
    retry.DisableForUnsafeHttpMethods();
    builder.AddRetry(retry);

    builder.AddCircuitBreaker(new HttpCircuitBreakerStrategyOptions
    {
        FailureRatio      = 0.5,
        SamplingDuration  = TimeSpan.FromSeconds(30),
        MinimumThroughput = 10,
        BreakDuration     = TimeSpan.FromSeconds(15)
    });

    // Per-attempt timeout so one slow attempt can't consume the whole budget
    builder.AddTimeout(TimeSpan.FromSeconds(3));
});
```

```csharp
// The typed client — token propagated, structured dependency logging
public sealed class PayrollGatewayClient(HttpClient http, ILogger<PayrollGatewayClient> logger)
    : IPayrollGatewayClient
{
    public async Task<PayslipDto?> GetPayslipAsync(int employeeId, CancellationToken ct)
    {
        var sw = Stopwatch.StartNew();
        using var response = await http.GetAsync($"payslips/{employeeId}", ct);
        logger.LogInformation(
            "Dependency {Dependency} {Operation} returned {StatusCode} in {ElapsedMs}ms",
            "PayrollGateway", "GetPayslip", (int)response.StatusCode, sw.ElapsedMilliseconds);

        response.EnsureSuccessStatusCode();
        return await response.Content.ReadFromJsonAsync<PayslipDto>(ct);
    }
}
```

`AddStandardResilienceHandler()` is an acceptable starting point, but it retries unsafe methods by
default — on clients that send POST/PUT/PATCH/DELETE, configure it as
`.AddStandardResilienceHandler(o => o.Retry.DisableForUnsafeHttpMethods())`, and don't add it on
top of a custom `AddResilienceHandler` (that would stack two pipelines).

## Review checklist

- [ ] Typed/named client via `IHttpClientFactory`; no manual `HttpClient`.
- [ ] Explicit total + per-attempt timeouts.
- [ ] Retries limited to transient failures on idempotent/safe operations; backoff + jitter.
- [ ] Circuit breaker / concurrency limit on critical dependencies; no unreviewed handler stacking.
- [ ] `CancellationToken` passed to every outbound call.
- [ ] Dependency logs carry name/operation/outcome/duration — no secrets or payloads.
