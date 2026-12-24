---
name: blazor-security-practices
description: Cognine's Blazor security practices - authorization always in two layers (Authorize attribute on pages and AuthorizeView in markup are UX only; every sensitive operation is authorised again in the service or API), Blazor Server circuit security (DetailedErrors only in Development, disconnected-circuit retention limits, SignalR max message size and timeouts, hub endpoint requiring authorization), and protecting sensitive data (never passwords or tokens in component state, ProtectedLocalStorage/ProtectedSessionStorage for sensitive values in Server, everything in WASM state is visible to the user, server-side validation of all input, Content Security Policy on the host page). Use whenever writing auth, authorization UI, Program.cs circuit or hub config, browser storage, error UI, or anything handling credentials or user input in Blazor. Complements the security hook.
---

# Cognine Blazor — Security Practices

A companion hook (`hooks/scripts/check_blazor_security.py`) blocks the 🚫 items: detailed circuit
errors enabled unconditionally, an unprotected Blazor hub endpoint, sensitive values written to
plain browser storage, exception details shown to users, and hardcoded secrets.

## Authorization — always two layers

UI-level authorization (hiding buttons and menus) is **user experience only — not a security
control**. A determined user can call the underlying API or service directly (and in Blazor Server
an authenticated circuit can invoke any component on the server). **Every sensitive operation is
authorised on the server side regardless of what the UI shows.**

```razor
@* Page-level — route is only accessible to authenticated users with the Admin role *@
@attribute [Authorize(Roles = "Admin")]

@* Fine-grained UI — show different content to different roles *@
<AuthorizeView Roles="Admin,HRManager">
    <Authorized>
        <button @onclick="ApproveEmployee" class="btn btn-success">
            Approve
        </button>
    </Authorized>
    <NotAuthorized>
        <span class="text-muted">Approval requires HR Manager role.</span>
    </NotAuthorized>
</AuthorizeView>

@* Check authorization in code (not just markup) for dynamic scenarios *@
@code {
    /// <summary>Authentication state from the CascadingAuthenticationState provider.</summary>
    [CascadingParameter]
    private Task<AuthenticationState> AuthState { get; set; } = default!;

    private async Task<bool> CanApproveAsync()
    {
        var auth = await AuthState;
        return auth.User.IsInRole("HRManager") || auth.User.IsInRole("Admin");
    }
}

@* ⚠️ This only hides the UI — the service call must ALSO check authorization *@
@* In EmployeeService.ApproveAsync() — always verify server-side too *@
```

- Server side: the Application service (Blazor Server) or API endpoint (WASM) checks the policy/role
  **and** resource-level access (this user may act on *this* record) before acting.
- Use `AuthorizeRouteView` in the router so `[Authorize]` on pages is enforced at navigation.

## Blazor Server — circuit security

Each browser tab keeps a persistent SignalR **circuit**; all component interactions flow through
it. An unauthenticated circuit can interact with any component on the server — not just the ones
visible in the browser.

```csharp
// Program.cs — secure circuit configuration
builder.Services.AddServerSideBlazor(options =>
{
    // Disable detailed errors in production — they can reveal server internals
    options.DetailedErrors = builder.Environment.IsDevelopment();

    // Release circuit memory after 3 minutes of disconnection
    options.DisconnectedCircuitRetentionPeriod = TimeSpan.FromMinutes(3);

    // Max disconnected circuits held in memory simultaneously
    options.DisconnectedCircuitMaxRetained = 100;
});

// Hub options — limit message size and timeouts on the SignalR hub
builder.Services.AddSignalR(options =>
{
    options.MaximumReceiveMessageSize = 32 * 1024;  // 32KB max message
    options.ClientTimeoutInterval     = TimeSpan.FromSeconds(60);
    options.KeepAliveInterval         = TimeSpan.FromSeconds(15);
});

// Route-level protection — require auth on the Blazor hub endpoint
app.MapBlazorHub().RequireAuthorization();
```

**.NET 8+ Blazor Web App equivalent** (same settings, new registration API):

```csharp
builder.Services.AddRazorComponents()
    .AddInteractiveServerComponents(options =>
    {
        options.DetailedErrors = builder.Environment.IsDevelopment();
        options.DisconnectedCircuitRetentionPeriod = TimeSpan.FromMinutes(3);
        options.DisconnectedCircuitMaxRetained = 100;
    })
    .AddHubOptions(options =>
    {
        options.MaximumReceiveMessageSize = 32 * 1024;
        options.ClientTimeoutInterval     = TimeSpan.FromSeconds(60);
        options.KeepAliveInterval         = TimeSpan.FromSeconds(15);
    });
```

Rules:
- 🚫 `DetailedErrors` is **never** set to `true` unconditionally — only
  `builder.Environment.IsDevelopment()`.
- 🚫 `MapBlazorHub()` requires authorization. If an approved design needs anonymous interactive
  pages, confirm with the user and document it next to the call:
  `// anonymous-hub: WORK-123 reason` (the hook accepts this), and protect pages individually.
- Keep the 32 KB message limit unless a reviewed feature needs more.

## Protecting sensitive data

- **Never store passwords, tokens, or sensitive data in component state** — in WASM it lives in
  browser memory and is accessible to the user.
- In **Blazor Server**, persist sensitive values with **`ProtectedLocalStorage` /
  `ProtectedSessionStorage`** (namespace
  `Microsoft.AspNetCore.Components.Server.ProtectedBrowserStorage`) — they encrypt the data with
  ASP.NET Core Data Protection before storing it.
- 🚫 Never write tokens/passwords/secrets to **plain** browser storage (`Blazored.LocalStorage`,
  `Blazored.SessionStorage`, `localStorage` via JS) — the hook blocks writes under keys such as
  `token`, `jwt`, `password`, `secret`, `apikey`.
- In **Blazor WASM**, treat everything in component state as visible to the user — never load data
  the logged-in user must not see.
- **Validate all input server-side** — component validation is UI convenience and can be bypassed.
- Apply a **Content-Security-Policy** header to the host page to mitigate XSS.
- 🚫 Never show exception messages or stack traces to users (see `blazor-error-handling`).
- 🚫 No secrets or connection strings in code or committed `appsettings*.json` — use User Secrets
  locally and the approved secret store in deployed environments. WASM `wwwroot/appsettings.json`
  is **downloaded by every browser** — it must never contain secrets.

```razor
@* ✅ Storing sensitive data in Blazor Server — encrypted storage *@
@inject ProtectedLocalStorage ProtectedStorage

@code {
    private async Task SaveUserPreferencesAsync(UserPreferences prefs)
    {
        // Data is encrypted (ASP.NET Core Data Protection) before being stored in LocalStorage
        await ProtectedStorage.SetAsync("userPrefs",
            JsonSerializer.Serialize(prefs));
    }

    private async Task<UserPreferences?> LoadUserPreferencesAsync()
    {
        var result = await ProtectedStorage.GetAsync<string>("userPrefs");
        return result.Success
            ? JsonSerializer.Deserialize<UserPreferences>(result.Value!)
            : null;
    }
}
```

`ProtectedLocalStorage` uses JS interop, so call it from `OnAfterRenderAsync` or event handlers,
not during prerendering.

## Security checklist (per PR)

- [ ] Every sensitive operation authorised server-side, not only hidden in the UI.
- [ ] `DetailedErrors` only in Development; circuit retention and hub limits configured.
- [ ] Blazor hub requires authorization (or a documented, reviewed exception).
- [ ] No sensitive data in component state or plain browser storage.
- [ ] Server-side validation for all input; CSP on the host page.
- [ ] No exception details in the UI; no secrets in code or `appsettings` (incl. WASM `wwwroot`).
