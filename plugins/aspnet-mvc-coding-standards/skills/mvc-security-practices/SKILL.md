---
name: mvc-security-practices
description: Cognine's ASP.NET Core MVC security practices: cookie auth with HttpOnly/Secure cookies, a FallbackPolicy requiring authentication by default with explicit AllowAnonymous opt-outs, CSRF protection (ValidateAntiForgeryToken on every POST, never disabled per form or globally), three-layer input validation, SQL injection prevention (LINQ or FromSqlInterpolated only), security headers and Content-Security-Policy without unsafe-inline/unsafe-eval, forwarded headers only from known proxies, HTTPS everywhere, and secrets only in User Secrets, pipeline variables or Key Vault (never in code, appsettings, images, YAML or logs). Use whenever writing auth config, forms, POST actions, raw SQL, headers, appsettings, Dockerfiles or pipeline YAML, or reviewing authorization. Complements the security hook.
---

# Cognine ASP.NET Core MVC — Security Practices

A companion hook (`hooks/scripts/check_security_practices.py`) blocks writes containing
hardcoded secrets/connection-string passwords (in code, appsettings, pipeline YAML, Dockerfiles
and compose files), string-built SQL, `FromSqlRaw` with interpolation, disabled antiforgery on
forms or globally, `Html.BeginForm` without a token, insecure cookie flags, `RequireHttpsMetadata
= false` outside Development, CSP `unsafe-inline`/`unsafe-eval` without a documented exception,
cleared forwarded-header trust lists, and exception details returned to clients.

## Authentication & authorisation — secure by default

Three models are supported: role-based (`Roles = "Admin"`), named policies
(`Policy = "CanApproveLeave"`), and resource-based checks. The **FallbackPolicy is mandatory**:
every endpoint requires authentication unless explicitly marked `[AllowAnonymous]`. Developers
opt *out* of security for public pages instead of opting *in*.

```csharp
// Program.cs — configure authentication and a secure FallbackPolicy
builder.Services
    .AddAuthentication("Cookies")
    .AddCookie(options =>
    {
        options.LoginPath           = "/Account/Login";
        options.AccessDeniedPath    = "/Account/AccessDenied";
        options.ExpireTimeSpan      = TimeSpan.FromMinutes(60);
        options.SlidingExpiration   = true;
        options.Cookie.HttpOnly     = true;                       // Inaccessible to JavaScript
        options.Cookie.SecurePolicy = CookieSecurePolicy.Always;  // HTTPS only
    });

builder.Services.AddAuthorization(options =>
{
    // Every endpoint requires authentication unless [AllowAnonymous] is applied
    options.FallbackPolicy = new AuthorizationPolicyBuilder()
        .RequireAuthenticatedUser()
        .Build();

    // Fine-grained policies for specific permissions
    options.AddPolicy("HRManagerOnly",
        p => p.RequireRole("HRManager", "Admin"));
    options.AddPolicy("CanApproveLeave",
        p => p.RequireRole("Manager", "HRManager", "Admin")
              .RequireClaim("department"));
});

// In controllers — explicit opt-out for public pages
[AllowAnonymous]  // This page is intentionally public
public IActionResult Privacy() => View();
```

Rules: never `Cookie.HttpOnly = false` or `CookieSecurePolicy.None`; every `[AllowAnonymous]`
must be intentional (comment why); prefer named policies over scattering role strings.

## CSRF protection

Use form **Tag Helpers** (`asp-antiforgery` defaults to true and injects the token). Validate
on every state-changing action.

```cshtml
@* ✅ CORRECT — Tag Helper form auto-includes the anti-forgery token *@
<form asp-action="Create" asp-controller="Employees" method="post">
    @* asp-antiforgery="true" is the default — do NOT set it to false *@
    <input asp-for="FirstName" class="form-control" />
    <button type="submit">Save</button>
</form>
```

```csharp
// ✅ CORRECT — controller validates the token on POST
[HttpPost]
[ValidateAntiForgeryToken]  // Returns 400 if token is missing or invalid
public async Task<IActionResult> Create(EmployeeCreateViewModel vm, CancellationToken ct)
{
    var dto = _mapper.Map<EmployeeCreateDto>(vm);
    await _employeeService.CreateAsync(dto, ct);
    return RedirectToAction(nameof(Index));
}

// ❌ NEVER — disabling CSRF protection on a state-changing action
// [IgnoreAntiforgeryToken]  — only acceptable on pure API endpoints
// called by AJAX with a custom request header, not by HTML forms
```

- Never `asp-antiforgery="false"`.
- Never `Html.BeginForm()` without `@Html.AntiForgeryToken()` (prefer Tag Helpers).
- `[IgnoreAntiforgeryToken]` only on pure API endpoints (`[ApiController]`) called by AJAX
  with a custom header.
- AJAX POSTs from MVC pages send the token in a request header.

## Input validation — defence in depth

No single layer is trusted alone:

```csharp
// Layer 1: ViewModel — data annotations (runs in ModelState, before the action body)
public class EmployeeCreateViewModel
{
    [Required(ErrorMessage = "First name is required.")]
    [MaxLength(100, ErrorMessage = "First name cannot exceed 100 characters.")]
    [RegularExpression(@"^[A-Za-z\s'-]+$",
        ErrorMessage = "First name may only contain letters, spaces, hyphens.")]
    public string FirstName { get; set; } = string.Empty;

    [Required, EmailAddress, MaxLength(254)]
    public string Email { get; set; } = string.Empty;
}

// Layer 2: FluentValidation in Application — business-rule validation
public class EmployeeCreateValidator : AbstractValidator<EmployeeCreateDto>
{
    public EmployeeCreateValidator()
    {
        RuleFor(x => x.Email)
            .NotEmpty().EmailAddress().MaximumLength(254);

        RuleFor(x => x.Salary)
            .GreaterThan(0)
            .LessThanOrEqualTo(500_000)
            .WithMessage("Salary must be between 1 and 500,000.");
    }
}

// Layer 3: Service / Domain — final invariant enforcement
if (await _repo.ExistsAsync(dto.Email, ct))
    throw new DomainException($"Email '{dto.Email}' is already registered.");
```

Razor auto-encodes `@Model.Value`; avoid `@Html.Raw(...)` on anything containing user input.

## SQL injection prevention

EF Core LINQ is parameterised automatically. When raw SQL is genuinely necessary, use
**`FromSqlInterpolated`**. `FromSqlRaw` with concatenation **or** an interpolated `$"..."`
string is prohibited — it looks safe but does not parameterise.

```csharp
// ✅ CORRECT — EF Core LINQ query: always parameterised automatically
var employees = await _db.Employees
    .Where(e => e.LastName == filter.SearchTerm && !e.IsDeleted)
    .OrderBy(e => e.LastName)
    .ToListAsync(ct);

// ✅ CORRECT — Raw SQL with interpolation: values are auto-parameterised
var results = await _db.Employees
    .FromSqlInterpolated($"EXEC sp_GetEmployeesByDept {deptId}, {status}")
    .ToListAsync(ct);

// ❌ NEVER — string concatenation creates a SQL injection vulnerability
var sql = "SELECT * FROM Employees WHERE LastName = '" + userInput + "'";

// ❌ NEVER — FromSqlRaw with unsanitised input is equally dangerous
var results = _db.Employees.FromSqlRaw(
    $"SELECT * FROM Employees WHERE LastName = '{userInput}'");
```

## Security headers

Added once in middleware **before `UseRouting`**, applied to every response.

```csharp
app.Use(async (ctx, next) =>
{
    var h = ctx.Response.Headers;
    h.Append("X-Frame-Options",        "SAMEORIGIN");                 // clickjacking
    h.Append("X-Content-Type-Options", "nosniff");                    // MIME sniffing
    h.Append("Referrer-Policy",        "strict-origin-when-cross-origin");
    h.Append("Permissions-Policy",     "camera=(), microphone=(), geolocation=()");
    h.Remove("Server");                                               // tech disclosure
    h.Remove("X-Powered-By");
    await next();
});

// HSTS — tells browsers to only access this domain over HTTPS for 1 year
app.UseHsts();
app.UseHttpsRedirection();
```

## Secrets management

Secrets — DB passwords, API keys, signing keys, connection strings — **never** appear in
source or any committed config file (including `appsettings.Development.json`).

| Environment | Source |
|---|---|
| Local development | **User Secrets** (`dotnet user-secrets`) — stored outside the project folder |
| CI/CD | Environment variables injected by the pipeline |
| Production | **Azure Key Vault via Managed Identity** — no credential in any file |

```csharp
// ✅ Local development — User Secrets (stored in %APPDATA%/Microsoft/UserSecrets/)
// dotnet user-secrets init
// dotnet user-secrets set "ConnectionStrings:HRDatabase" "Server=...;Password=..."

// ✅ Production — Azure Key Vault with Managed Identity
var kvUri = new Uri($"https://{builder.Configuration["KeyVault:Name"]}.vault.azure.net/");
builder.Configuration.AddAzureKeyVault(kvUri, new DefaultAzureCredential());
// Secrets are then accessible as: config["MySecretName"]
```

```jsonc
// ❌ PROHIBITED — plaintext secret in any committed config file
{
  "ConnectionStrings": {
    "HRDatabase": "Server=prod-sql;Password=MySuperSecretPassword"
  }
}
```

Connection strings with `Integrated Security=True` / `Trusted_Connection=True` /
`Authentication=Active Directory Managed Identity` carry no secret and are fine in
`appsettings.json`. Never ask the user to paste a real credential into the chat; tell them to
set it with `dotnet user-secrets set` instead.

## Security hardening additions

### HTTPS and cookies
Use **HTTPS everywhere** in non-development environments and secure cookie settings appropriate to
the authentication model (`HttpOnly`, `SecurePolicy.Always`, `SameSite` suited to the flow). For
JWT bearer auth, never set `RequireHttpsMetadata = false` outside Development
(`options.RequireHttpsMetadata = !builder.Environment.IsDevelopment();` is acceptable).

### Explicit authorization
Authorization is **explicit**: no controller/action relies on the *absence* of `[Authorize]`
being understood as intentional. The FallbackPolicy secures everything by default, and every
public endpoint is deliberately marked `[AllowAnonymous]` with a comment saying why.

### Antiforgery
- For MVC/browser flows, **retain antiforgery** for every state-changing request.
- **Never disable antiforgery globally** (e.g. `options.Filters.Add(new
  IgnoreAntiforgeryTokenAttribute())`) to make an integration work around a client-side issue —
  fix the client (send the token header) instead.
- For **API endpoints using non-cookie bearer authentication**, document the applicable CSRF
  model (bearer tokens are not sent automatically by browsers) instead of copying MVC
  form-antiforgery patterns blindly.

### Content-Security-Policy
Use a **Content-Security-Policy** where applicable and avoid `'unsafe-inline'` / `'unsafe-eval'`
unless there is a documented exception. Prefer nonces or hashes for necessary inline scripts.

```csharp
// Added to the security-headers middleware (before UseRouting)
h.Append("Content-Security-Policy",
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; " +
    "object-src 'none'; frame-ancestors 'self'; base-uri 'self'; form-action 'self'");
```

A documented exception is a comment containing `csp-exception:` and a work item on the same or
previous line, e.g. `// csp-exception: WORK-456 legacy charting library needs inline styles`.

### Forwarded headers
**Do not trust forwarded headers from arbitrary clients.** Configure known proxies/networks
before using forwarded host, scheme, or client IP for security decisions (including rate-limit
partitions and audit logs). Never clear the trust lists.

```csharp
builder.Services.Configure<ForwardedHeadersOptions>(o =>
{
    o.ForwardedHeaders = ForwardedHeaders.XForwardedFor | ForwardedHeaders.XForwardedProto;
    o.KnownProxies.Add(IPAddress.Parse(builder.Configuration["Network:ReverseProxyIp"]!));
    // ❌ never: o.KnownNetworks.Clear(); o.KnownProxies.Clear();  — trusts every client
});
```

### Secrets — everywhere, not just source
No secrets in **source code, committed appsettings, container images (Dockerfile `ENV`/`ARG`),
pipeline YAML, or logs**. Use the organisation's approved secret store (Key Vault) and
managed/service identity. Pipelines reference secret variables (`$(DbPassword)`,
`${{ secrets.DB_PASSWORD }}`), never literals.

### Authorization review
Review every authentication/authorization change for **privilege escalation**, **insecure direct
object references** (always check the current user may access *this* record — resource-based
authorization), **over-broad roles**, and **missing resource-level authorization**.

### Dependencies
Treat dependency upgrades as **security work**: review vulnerable-package alerts
(`dotnet list package --vulnerable`) and upgrade supported packages promptly.

## Security checklist (per PR)

- [ ] FallbackPolicy configured; every `[AllowAnonymous]` intentional.
- [ ] Auth cookie `HttpOnly = true`, `SecurePolicy = Always`.
- [ ] Every POST/PUT/DELETE form action has `[ValidateAntiForgeryToken]`; no antiforgery disabled.
- [ ] Validation at all three layers for new inputs.
- [ ] No string-built SQL; raw SQL only via `FromSqlInterpolated`.
- [ ] Security headers + HSTS + HTTPS redirection present.
- [ ] No secrets in any committed file, image, pipeline YAML, or log.
- [ ] Every endpoint's authorization is explicit; public ones deliberately marked.
- [ ] Antiforgery never disabled globally; bearer-token APIs have a documented CSRF model.
- [ ] CSP present without unsafe-inline/unsafe-eval (or a documented exception).
- [ ] Forwarded headers trusted only from known proxies/networks.
- [ ] Auth changes reviewed for privilege escalation, IDOR, over-broad roles.
- [ ] Vulnerable-package alerts reviewed.
