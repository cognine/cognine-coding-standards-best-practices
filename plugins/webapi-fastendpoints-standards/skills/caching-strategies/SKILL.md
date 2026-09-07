---
name: caching-strategies
description: Use when adding caching to a Web API or FastEndpoints project - choosing between response caching and output caching, configuring cache policies/invalidation, or adding a Redis-backed distributed cache.
---

# Caching Strategies

## Output Cache vs Response Caching

Use **Output Cache** (.NET 7+) for all new projects, not Response
Caching. Output Cache is server-controlled, supports tag-based
invalidation, and works even when a client sends `Cache-Control:
no-cache` — Response Caching honours the client's header and is only
suitable for simple scenarios.

```csharp
builder.Services.AddOutputCache(options =>
{
    options.AddBasePolicy(b => b.Cache().Expire(TimeSpan.FromSeconds(60)));

    options.AddPolicy("EmployeeList", b => b.Cache()
        .Expire(TimeSpan.FromSeconds(30))
        .Tag("employees")
        .VaryByQueryKeys("page", "size", "dept", "search"));
});
app.UseOutputCache();
```

Apply the policy to the read endpoint, and **invalidate by tag whenever
the underlying data changes** — a cached list endpoint that never gets
invalidated on create/update/delete is a bug, not just a performance
trade-off:

```csharp
[HttpGet]
[OutputCache(PolicyName = "EmployeeList")]
public async Task<IActionResult> GetAll(...) => ...;

[HttpPost]
public async Task<IActionResult> Create(..., [FromServices] IOutputCacheStore cache, ...)
{
    var result = await _service.CreateAsync(...);
    await cache.EvictByTagAsync("employees", ct);
    return CreatedAtAction(...);
}
```

## Distributed cache — Redis

Use `IDistributedCache` (backed by Redis) for data that should survive an
app restart or be shared across multiple API instances — typically
reference data (departments, lookup lists), not per-request state.

- Register it via `AddStackExchangeRedisCache`.
- Use it **only in Application services, never in controllers/endpoints**
  directly.
- Always set an explicit expiry (`AbsoluteExpirationRelativeToNow`) —
  an entry with no expiry is a slow leak.

```csharp
var cached = await _cache.GetStringAsync(key, ct);
if (cached is not null) return JsonSerializer.Deserialize<IList<DepartmentDto>>(cached)!;

var dto = _mapper.Map<IList<DepartmentDto>>(await _deptRepo.GetAllAsync(ct));
await _cache.SetStringAsync(key, JsonSerializer.Serialize(dto),
    new DistributedCacheEntryOptions { AbsoluteExpirationRelativeToNow = TimeSpan.FromHours(1) }, ct);
```

## Review checklist

- Does every new cached read endpoint have a corresponding invalidation
  path on the write operations that affect it?
- Is `IDistributedCache`/Redis usage confined to services, not leaking
  into the API layer?
- Does every distributed-cache entry set an explicit expiry?
