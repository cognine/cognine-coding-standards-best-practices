---
name: blazor-approved-libraries
description: Cognine's approved NuGet libraries for Blazor with minimum versions - MudBlazor 6.0+ (Material component library), Blazored.FluentValidation 2.1+, Blazored.LocalStorage 4.0+ and Blazored.SessionStorage 2.0+ (WASM browser storage), Fluxor 5.0+ (Redux-style state), bUnit 1.26+ (component tests), Microsoft.AspNetCore.Components.Authorization matching the SDK version, Serilog.Extensions.Logging 7.0+, and Append.Blazor.Printing 2.0+. Any other package needs a security and licence review. Use whenever adding a NuGet package to a Blazor project, choosing a UI, validation, storage, state, testing, logging or printing library, or reviewing dependencies. Complements the approved-libraries hook that blocks versions below the minimum and a Components.Authorization version that does not match the target framework.
---

# Cognine Blazor — Approved Libraries

Consistent libraries across projects reduce the learning curve when developers move between teams
and simplify vulnerability monitoring. A companion hook
(`hooks/scripts/check_approved_libraries.py`) blocks approved packages pinned **below** their
minimum, and a `Microsoft.AspNetCore.Components.Authorization` major version that doesn't match the
project's target framework; it prints a review note for unlisted packages.

| Package | Min version | Purpose |
|---|---|---|
| `MudBlazor` | ≥ 6.0 | Comprehensive Material Design component library — tables, dialogs, forms, charts |
| `Blazored.FluentValidation` | ≥ 2.1 | Integrates FluentValidation with Blazor `EditForm` |
| `Blazored.LocalStorage` | ≥ 4.0 | Browser LocalStorage access for WASM — persist user preferences |
| `Blazored.SessionStorage` | ≥ 2.0 | Browser SessionStorage for WASM — session-scoped data |
| `Fluxor` (`Fluxor.Blazor.Web`) | ≥ 5.0 | Redux-style state management for complex multi-page state |
| `bUnit` | ≥ 1.26 | Component unit testing — renders Blazor components in a test context |
| `Microsoft.AspNetCore.Components.Authorization` | **Match SDK** | `AuthorizeView`, `AuthorizeRouteView`, `IAuthorizationService` |
| `Serilog.Extensions.Logging` | ≥ 7.0 | Structured logging for Blazor components |
| `Append.Blazor.Printing` | ≥ 2.0 | Component-level print support without JS interop |

"Match SDK" means the package's **major version equals the project's .NET major**
(`net8.0` → 8.x, `net9.0` → 9.x, `net10.0` → 10.x).

## Notes

- **Prefer MudBlazor components** before writing custom components or reaching for JS interop
  (see `blazor-js-interop`).
- `Blazored.LocalStorage` / `SessionStorage` store **plain text** in the browser — never tokens,
  passwords or sensitive data there (see `blazor-security-practices`; the security hook blocks
  storing values under sensitive keys). In Blazor Server use `ProtectedLocalStorage` /
  `ProtectedSessionStorage` (framework, no package) for anything sensitive.
- Fluxor only when the state-management criteria justify it (see `blazor-state-management`).
- Companion packages used by the standard's own samples and tests don't need a separate review:
  `FluentValidation`, `xunit` / `MSTest`, `Moq`, `FluentAssertions`, `Microsoft.NET.Test.Sdk`,
  `coverlet.collector`, `Microsoft.Playwright` (page end-to-end tests), framework
  `Microsoft.AspNetCore.Components.*` and `Microsoft.Extensions.*` packages, and the
  `bunit.web`/`bunit.core` sub-packages.

## Before adding any other package

1. Check whether MudBlazor, an approved package, or the framework already covers the need.
2. If not, tell the user it requires a **security and licence review** before adoption — don't add
   it silently.
3. When upgrading UI libraries (e.g. MudBlazor major versions), note breaking component-parameter
   changes in the PR (see `blazor-branching-strategy`).
