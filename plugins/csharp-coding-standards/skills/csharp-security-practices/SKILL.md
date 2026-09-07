---
name: csharp-security-practices
description: Cognine's C# security practices - never hardcode secrets (use Azure Key Vault + Managed Identity), validate/sanitise all inputs, use parameterised EF Core/LINQ queries to prevent SQL injection, enforce HTTPS and security headers, and the per-PR security checklist. Use this skill whenever writing or reviewing C# code that handles credentials/connection strings, builds SQL, accepts user input, configures ASP.NET Core middleware, or whenever the user asks about security review. This complements the automated secret/SQL-injection scan hook that runs on every C# file edit.
---

# Cognine C# Security Practices

Source: Cognine C# Coding Standards & Best Practices Guide, AzureApps Practice, v1.0, Section 8.

A companion hook (`hooks/scripts/check_security_practices.py`) automatically scans every C#
file edit for hardcoded secrets and unsafe SQL string-building and blocks the write. This
skill is the guidance you should already be following so that hook never has anything to
catch.

## 8.1 Secret management — never hardcode credentials

All secrets come from **Azure Key Vault** via **Managed Identity** — never from source code,
`appsettings.json`, or hardcoded connection strings.

```csharp
// DO — all secrets via Azure Key Vault with Managed Identity
builder.Configuration.AddAzureKeyVault(
    new Uri(builder.Configuration["KeyVaultUri"]!),
    new DefaultAzureCredential());

builder.Services.AddHttpClient<IPaymentGateway, PaymentGatewayClient>()
    .AddHttpMessageHandler<CorrelationIdHandler>()
    .AddPolicyHandler(GetRetryPolicy());

// AVOID — blocked by CI SAST scan and CMMI audit
private const string _apiKey = "sk-live-abc123...";
"ConnectionString": "Server=prod;Password=P@ssw0rd!"   // CMMI nonconformance
```

Never type a real API key, password, connection-string password, or token into a `.cs`,
`.json`, or `.config` file — including "just for a quick local test." Use user secrets,
environment variables, or Key Vault instead, and never ask the user to paste a live credential
into chat either (see the assistant's own credential-handling rules).

## 8.2 Input validation & sanitisation

Validate every external input with **FluentValidation** before it reaches business logic, and
sanitise anything rendered back as HTML.

```csharp
// Validate DTO using FluentValidation before processing
var validation = await _validator.ValidateAsync(request, ct);
if (!validation.IsValid)
    return Results.ValidationProblem(validation.ToDictionary());

// Sanitise HTML before storing or rendering
var safeHtml = HtmlEncoder.Default.Encode(userInput);

// Sanitise before output — Razor auto-encodes @model.Value;
// use MarkupString only with already-sanitised content.
```

## 8.3 Parameterised queries — no SQL injection

Always use EF Core/LINQ (which parameterises automatically) or explicit parameters for raw
SQL. **Never** string-interpolate or concatenate user input into a SQL string.

```csharp
// Safe — EF generates parameterised SQL
var customer = await _db.Customers
    .Where(c => c.Email == email)
    .FirstOrDefaultAsync(ct);

// Safe — explicit parameter for raw SQL
var result = await _db.Customers
    .FromSqlRaw("SELECT * FROM Customers WHERE Email = {0}", email)
    .ToListAsync(ct);

// AVOID — SQL injection, CMMI security nonconformance, blocked by SAST
var sql = $"SELECT * FROM Customers WHERE Email = '{email}'";
await _db.Database.ExecuteSqlRawAsync(sql);   // injection vector!
```

## 8.4 HTTPS & security headers

Every ASP.NET Core app must enforce HSTS/HTTPS redirection, antiforgery, and the standard
security response headers:

```csharp
app.UseHsts();
app.UseHttpsRedirection();
app.UseAntiforgery();

app.Use(async (ctx, next) => {
    ctx.Response.Headers.Append("X-Content-Type-Options", "nosniff");
    ctx.Response.Headers.Append("X-Frame-Options", "DENY");
    ctx.Response.Headers.Append("X-XSS-Protection", "1; mode=block");
    ctx.Response.Headers.Append("Referrer-Policy", "strict-origin");
    await next();
});
```

## 8.5 Security checklist — per PR

| Requirement | Enforced by |
|---|---|
| No secrets in source code or `appsettings.json` | Snyk / SonarQube SAST + this plugin's hook |
| Parameterised queries only — no string SQL concat | SonarQube SAST + this plugin's hook |
| All inputs validated with FluentValidation | Code review |
| HTTPS enforced; HSTS enabled | Integration test |
| Security headers applied via middleware | Integration test |
| JWT/OAuth 2.0 used for auth — no custom auth schemes | Architecture Board review |
| PII never logged — log masking applied | Serilog destructuring policy |
| NuGet packages updated — Dependabot PR raised | Dependabot / Renovate |
| OWASP Top 10 reviewed for any new endpoint/feature | Threat model document |

Walk this checklist explicitly before declaring a PR-sized change finished, and call out any
row you can't personally verify (e.g. Architecture Board review) rather than silently marking
it done.
