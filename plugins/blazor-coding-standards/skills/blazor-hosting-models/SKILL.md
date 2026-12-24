---
name: blazor-hosting-models
description: Cognine's Blazor hosting-model guidance - identify whether the project is Blazor Server (C# runs on the server, UI updates over a persistent SignalR circuit, can call services directly, one circuit per browser tab) or Blazor WebAssembly (runs in the browser, must call an API, slower first load, offline capable, scales independently), and apply the patterns that are correct for that model. Use this skill FIRST, before writing or reviewing any Blazor code, whenever the user starts Blazor work, asks which hosting model to choose, or when a pattern (data access, DI lifetimes, storage, security) depends on where the code runs.
---

# Cognine Blazor — Hosting Models: Know Which One You Are Using

Blazor is Microsoft's framework for building interactive web UIs in C# and .NET instead of
JavaScript. The component model is shared across hosting models, so the component standards in
this plugin apply everywhere — but **the most important thing to establish before writing any
Blazor code is which hosting model the project uses.** The two share the same component API but
differ in where code runs and which patterns are appropriate.

## Comparison

| Aspect | Blazor Server | Blazor WebAssembly (WASM) |
|---|---|---|
| Where C# runs | On the server — all component logic executes server-side | In the browser — .NET runtime compiled to WebAssembly |
| UI updates | Sent over a persistent **SignalR** connection (a "circuit") | Rendered locally in the browser, no round-trip for UI changes |
| Data access | Can call services directly (still via the Application layer) | **Must call an API** — cannot access server resources directly |
| Initial load | Fast first render — no large download | Slower first load — downloads .NET runtime + app DLLs |
| Offline support | No — requires a constant server connection | Yes — can run offline after the initial load |
| Scalability | Server maintains **one circuit per browser tab** | Scales independently — server only serves API requests |
| Best for | Internal apps, dashboards, real-time data | Public sites, offline scenarios, CDN-hosted apps |

## How to determine the model in an existing project

Check, in order:

1. `Program.cs` — `AddServerSideBlazor()` / `MapBlazorHub()` (Server, .NET 6/7 style);
   `AddRazorComponents().AddInteractiveServerComponents()` (Server interactivity, .NET 8+);
   `WebAssemblyHostBuilder.CreateDefault(args)` (WASM client); `AddInteractiveWebAssemblyComponents()`
   (WASM interactivity in a .NET 8+ Blazor Web App).
2. The project SDK — `Microsoft.NET.Sdk.BlazorWebAssembly` is a WASM client project.
3. `@rendermode` usage — `InteractiveServer`, `InteractiveWebAssembly`, or `InteractiveAuto` in a
   .NET 8+ Blazor Web App (a single app can mix models per component).

If it is still unclear, **ask the user** before writing code — don't guess.

## What changes with the model

| Concern | Blazor Server | Blazor WASM | See skill |
|---|---|---|---|
| Data access | Inject Application services (never DbContext/repositories) | Inject a client service that calls the API over `HttpClient` | `blazor-project-structure`, `blazor-dependency-injection` |
| `Scoped` lifetime | One per circuit (per browser tab) | One per browser session — effectively Singleton | `blazor-dependency-injection` |
| `Singleton` lifetime | **Shared by all users** — must be thread-safe, never per-user data | Shared by the one user | `blazor-dependency-injection` |
| Memory leaks | Undisposed subscriptions keep components alive for the whole circuit | Leaks the browser tab's memory | `blazor-component-lifecycle` |
| Sensitive data | Use `ProtectedLocalStorage`/`ProtectedSessionStorage` | Everything in component state is visible to the user | `blazor-security-practices` |
| Security surface | Circuit/hub configuration, detailed errors, message size | API authorization is the real control | `blazor-security-practices` |

In .NET 8+ Blazor Web Apps with per-component render modes, apply the column for **where that
component actually runs**, and remember that `InteractiveAuto` components must work under both.
