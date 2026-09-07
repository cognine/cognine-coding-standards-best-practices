---
name: csharp-approved-libraries
description: Cognine's approved third-party NuGet library list (FluentValidation, AutoMapper, Serilog, MediatR, Polly, Refit, xUnit, FluentAssertions, Moq, Bogus, Testcontainers, Microsoft.Identity.Web, Hangfire, System.Text.Json) and their approved major versions. Use this skill whenever adding a NuGet package, choosing a library for validation/mapping/logging/mediator/resilience/HTTP/testing/auth/background-jobs/serialisation, or reviewing a .csproj / package reference. This complements the automated approved-libraries hook that checks `dotnet add package` calls and .csproj edits.
---

# Cognine Approved C# Libraries

Source: Cognine C# Coding Standards & Best Practices Guide, AzureApps Practice, v1.0, Section 4.

A companion hook (`hooks/scripts/check_approved_libraries.py`) intercepts `dotnet add package`
commands and `.csproj` edits and warns when a package isn't on this list. This skill is the
reference Claude should consult *before* reaching for a library, so the hook rarely has to
warn at all.

## Approved library table

| Category | Library | NuGet package | Approved version |
|---|---|---|---|
| Validation | FluentValidation | `FluentValidation` | 11.x |
| Mapping | AutoMapper | `AutoMapper` | 13.x |
| Logging | Serilog | `Serilog` | 4.x |
| Logging sinks | Serilog.Sinks.Seq | `Serilog.Sinks.Seq` | 7.x |
| Mediator/CQRS | MediatR | `MediatR` | 12.x |
| Resilience | Polly | `Polly` | 8.x |
| HTTP client | Refit | `Refit` | 7.x |
| Testing | xUnit | `xUnit` | 2.x |
| Testing | FluentAssertions | `FluentAssertions` | 6.x |
| Testing | Moq | `Moq` | 4.x |
| Test data | Bogus | `Bogus` | 35.x |
| DB testing | Testcontainers | `Testcontainers.MsSql` | 3.x |
| Auth | Microsoft.Identity.Web | `Microsoft.Identity.Web` | 3.x |
| Background jobs | Hangfire | `Hangfire.AspNetCore` | 1.8.x |
| Serialisation | System.Text.Json | built-in (.NET 7+) | built-in |

Before adding any other third-party package, check whether one of these already covers the
need (e.g. don't add `Newtonsoft.Json` when `System.Text.Json` is built-in and approved; don't
add `NUnit`/`MSTest` when `xUnit` is standard here; don't add `AutoFixture` when `Bogus` is the
approved test-data generator). If a genuinely new capability is needed and nothing on this
list covers it, say so explicitly and flag it for Architecture Board approval rather than
silently adding it — the hook will also flag this at commit/add time.

## 4.1 FluentValidation — example

```csharp
// DO — validation class bound to a request DTO
public class CreateCustomerValidator : AbstractValidator<CreateCustomerRequest>
{
    public CreateCustomerValidator()
    {
        RuleFor(x => x.FirstName)
            .NotEmpty().WithMessage("First name is required.")
            .MaximumLength(100);

        RuleFor(x => x.Email)
            .NotEmpty()
            .EmailAddress().WithMessage("A valid email address is required.")
            .MaximumLength(256);

        RuleFor(x => x.DateOfBirth)
            .NotEmpty()
            .LessThan(DateOnly.FromDateTime(DateTime.Today))
            .WithMessage("Date of birth must be in the past.");
    }
}
```

Register validators as **Transient** in DI (see the `csharp-architecture-design` skill's DI
lifetime table) and register the FluentValidation validators via assembly scanning rather than
one-by-one where possible.
