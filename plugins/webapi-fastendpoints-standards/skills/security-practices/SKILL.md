---
name: security-practices
description: Use when implementing authentication, authorization, rate limiting, security headers, or handling any credential/secret in a Web API or FastEndpoints project. A companion hook blocks hardcoded secrets before they're written; this skill covers the broader security setup the hook doesn't check.
---

# Security Practices

## JWT authentication

Validate signature, expiry, issuer, and audience on every request, with
zero clock skew tolerance:

```csharp
builder.Services.AddAuthentication(JwtBearerDefaults.AuthenticationScheme)
    .AddJwtBearer(options =>
    {
        options.TokenValidationParameters = new TokenValidationParameters
        {
            ValidateIssuer = true, ValidateAudience = true, ValidateLifetime = true,
            ValidateIssuerSigningKey = true,
            ValidIssuer = config["Jwt:Issuer"], ValidAudience = config["Jwt:Audience"],
            IssuerSigningKey = new SymmetricSecurityKey(Encoding.UTF8.GetBytes(config["Jwt:Key"]!)),
            ClockSkew = TimeSpan.Zero
        };
    });
```

Note the signing key comes from configuration (`config["Jwt:Key"]`), never
a literal — see Secrets Management below.

## Role and policy-based authorization

Default to **secure by default**: a `FallbackPolicy` that requires
authentication on every endpoint, with `[AllowAnonymous]` as an explicit,
deliberate opt-out (health checks, Swagger UI). This inverted model means
a developer forgetting `[Authorize]` doesn't accidentally expose an
endpoint.

```csharp
builder.Services.AddAuthorization(options =>
{
    options.FallbackPolicy = new AuthorizationPolicyBuilder().RequireAuthenticatedUser().Build();
    options.AddPolicy("CanManageEmployees", p => p.RequireRole("Admin", "HRManager"));
});
```

FastEndpoints uses `Policies("...")`/`Roles("...")` in `Configure()`;
traditional controllers use `[Authorize(Policy = "...")]`.

## Rate limiting

Apply a general limit to the whole API and a stricter limit to
authentication endpoints specifically, to blunt brute-force attempts
against credentials:

```csharp
options.AddFixedWindowLimiter("api", opt => { opt.Window = TimeSpan.FromMinutes(1); opt.PermitLimit = 100; });
options.AddFixedWindowLimiter("auth", opt => { opt.Window = TimeSpan.FromMinutes(15); opt.PermitLimit = 5; });
```

Return a 429 `ProblemDetails` with a `Retry-After` header on rejection,
not a bare status code.

## Security headers

Set defensive headers on every response and strip headers that reveal
server technology:

```csharp
h.Append("X-Frame-Options", "DENY");
h.Append("X-Content-Type-Options", "nosniff");
h.Append("Referrer-Policy", "strict-origin-when-cross-origin");
h.Append("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'");
h.Remove("Server");
h.Remove("X-Powered-By");
```

## Secrets management

**Never store API keys, database passwords, or JWT signing keys in
appsettings.json or source code.** A pre-write hook blocks the most
obvious cases of this (literal passwords in connection strings, literal
values assigned to fields named like `ApiKey`/`SecretKey`, private key
blocks) — but don't rely on the hook as the primary defense; write
config-driven code from the start:

- Local development → `dotnet user-secrets` (stored outside the repo).
- CI/CD → pipeline secret variables injected as environment variables.
- Production → Azure Key Vault via `DefaultAzureCredential` / managed
  identity — no credentials in any file.
- Rotate all secrets on a maximum 90-day policy.

If a hook blocks a write because of what looks like a secret, the fix is
almost always to route the value through `IConfiguration`, an environment
variable, or a Key Vault reference — not to obfuscate the literal to get
past the check.

## Review checklist

- Is authorization secure-by-default (`FallbackPolicy` + explicit
  `[AllowAnonymous]`), rather than opt-in `[Authorize]` per endpoint?
- Are auth endpoints under a stricter rate limit than the general API?
- Does every credential/key trace back to configuration, an environment
  variable, or Key Vault — never a string literal?
