---
name: mvc-linting-formatting
description: Cognine's ASP.NET Core MVC linting and formatting setup: the solution-root .editorconfig (CRLF, 4-space C#, Allman braces, var rules, analyzer severities), mandatory project settings (Nullable, ImplicitUsings, EnforceCodeStyleInBuild, AnalysisLevel latest-Recommended, nullable warnings as errors), Directory.Build.props, Central Package Management with versions aligned to the target .NET major, no global or unjustified analyzer suppressions (NoWarn, severity none, pragma, SuppressMessage need a work item), and recommended analysers with dotnet format in CI. Use whenever creating or editing a .csproj, .editorconfig, Directory.Build.props or Directory.Packages.props, adding a suppression, or fixing analyzer warnings. Complements the csproj and platform-baseline hooks.
---

# Cognine ASP.NET Core MVC — Linting, Hinting & Automated Formatting

Companion hooks: `check_csproj_rules.py` blocks new `.csproj` files missing the mandatory
`<PropertyGroup>` settings (unless a `Directory.Build.props` supplies them) and
`<PackageReference>` entries carrying a `Version` attribute when Central Package Management is
in use; `check_platform_baseline.py` blocks global or unjustified analyzer suppressions and
unsupported target frameworks / `LangVersion` values (see `mvc-platform-baseline`).

## `.editorconfig` — solution root

Placed at the solution root; overrides individual IDE settings for everyone.

```ini
# /.editorconfig — placed at solution root, applies to all projects
root = true

[*]
charset                  = utf-8
end_of_line              = crlf
insert_final_newline     = true
trim_trailing_whitespace = true

[*.cs]
indent_style                                  = space
indent_size                                   = 4
dotnet_sort_system_directives_first           = true
dotnet_separate_import_directive_groups       = false
csharp_new_line_before_open_brace             = all
csharp_prefer_braces                          = true:warning
csharp_style_var_when_type_is_apparent        = true:suggestion
csharp_style_var_for_built_in_types           = false:warning
dotnet_diagnostic.CA1062.severity             = error    # Validate public method args
dotnet_diagnostic.CA2007.severity             = warning  # Use ConfigureAwait
dotnet_diagnostic.CS8600.severity             = error    # Nullable dereferences

[*.cshtml]
indent_size = 2

[*.json]
indent_size = 2
```

What this means when writing code:
- Allman braces (opening brace on its own line) everywhere; braces always, even for one-line
  `if` bodies (`csharp_prefer_braces = true:warning`).
- `var` only when the type is apparent from the right-hand side; **never** `var` for built-in
  types (`int count = 0;`, not `var count = 0;`).
- `System.*` usings first.
- Validate arguments of public methods (CA1062) — guard with
  `ArgumentNullException.ThrowIfNull(x);`.
- 4-space indent in `.cs`, 2-space in `.cshtml` and `.json`; CRLF line endings.

## Nullable reference types — mandatory on all projects

Every `.csproj` includes:

```xml
<!-- Every .csproj file in the solution MUST include these settings -->
<PropertyGroup>
  <TargetFramework>net10.0</TargetFramework>       <!-- .NET 10 LTS — see mvc-platform-baseline -->
  <Nullable>enable</Nullable>
  <ImplicitUsings>enable</ImplicitUsings>
  <EnforceCodeStyleInBuild>true</EnforceCodeStyleInBuild>
  <AnalysisLevel>latest-Recommended</AnalysisLevel> <!-- controlled analyzer baseline -->
  <!-- Promote most critical nullable violations from warnings to build errors -->
  <WarningsAsErrors>CS8600;CS8602;CS8603;CS8604</WarningsAsErrors>
  <!-- No <LangVersion> — use the target framework's default (C# 14 on .NET 10) -->
</PropertyGroup>
```

These may instead live in a solution-root `Directory.Build.props` so every project inherits
them — the hook accepts either. Never suppress nullable warnings with `!` to make the build
pass without understanding why; never disable `<Nullable>` per file with `#nullable disable`
to dodge errors.

## Project-wide build & analyzer baseline

The `.editorconfig` and nullable rules above remain mandatory. New or upgraded solutions also:

- Put settings that must be consistent across all projects in a solution-root
  **`Directory.Build.props`** (the block above is the recommended content).
- Use Central Package Management and keep package versions **aligned with the target .NET major
  version** where applicable (EF Core 10 / ASP.NET Core 10 packages on .NET 10).
- Use a **controlled `AnalysisLevel` / `AnalysisMode`** (`latest-Recommended` for new solutions)
  instead of relying on each developer's IDE settings. The csproj hook requires one of them.
- Escalate **security, reliability, correctness, and nullable** analyzer violations to
  build-blocking severity where practical (e.g. `dotnet_analyzer_diagnostic.category-Security.severity
  = error` in `.editorconfig`).
- Run `dotnet format --verify-no-changes` (or the team's approved equivalent) in CI.

### Suppressions: narrow, justified, documented — never global

**Never suppress analyzer warnings globally.** Every suppression is narrow, states the reason, and
carries a work-item reference. The platform-baseline hook enforces these forms:

| Where | 🚫 Blocked | ✅ Accepted |
|---|---|---|
| `.csproj` / `Directory.Build.props` | `<NoWarn>CA1062;CA2007</NoWarn>` | Same, with `<!-- suppression-justified: WORK-123 reason -->` beside it — and only for a narrow, reviewed set |
| `.editorconfig` | `dotnet_diagnostic.CA1062.severity = none` | Same, with a `# WORK-123: reason` comment on the line above, ideally scoped to a narrow file glob |
| `GlobalSuppressions.cs` / assembly-level | `[assembly: SuppressMessage("...", "CA1062")]` | `[assembly: SuppressMessage("...", "CA1062", Justification = "WORK-123: reason", Scope = "member", Target = "...")]` |
| Code | `#pragma warning disable CA1062` | `#pragma warning disable CA1062 // WORK-123: reason` … `#pragma warning restore CA1062` |

If Claude can't name the work item, it asks the user rather than inventing one — and prefers
fixing the warning over suppressing it.

## Central Package Management

All versions are declared **once** in `Directory.Packages.props` at the solution root;
`.csproj` files reference packages **without** a version.

```xml
<!-- /Directory.Packages.props — placed at solution root -->
<Project>
  <PropertyGroup>
    <ManagePackageVersionsCentrally>true</ManagePackageVersionsCentrally>
  </PropertyGroup>
  <ItemGroup>
    <PackageVersion Include="AutoMapper"                    Version="12.0.1" />
    <PackageVersion Include="FluentValidation"              Version="11.9.0" />
    <PackageVersion Include="Microsoft.EntityFrameworkCore" Version="10.0.0" />
    <PackageVersion Include="Serilog.AspNetCore"            Version="8.0.2" />
    <PackageVersion Include="Swashbuckle.AspNetCore"        Version="6.6.2" />
  </ItemGroup>
</Project>
```

```xml
<!-- In each .csproj — reference packages WITHOUT specifying a version -->
<PackageReference Include="AutoMapper" />
<PackageReference Include="Serilog.AspNetCore" />
```

To add a package: add the `<PackageVersion>` line to `Directory.Packages.props`, then the
version-less `<PackageReference>` to the project (with CPM enabled, `dotnet add package`
does this automatically).

## Recommended analysers

| Tool | How to install | What it enforces |
|---|---|---|
| StyleCop.Analyzers | NuGet package per project | SA naming rules, XML doc presence, using-directive ordering |
| SonarLint for Visual Studio | VS extension | Real-time S-rules: bugs, code smells, security hotspots |
| Microsoft.CodeAnalysis.NetAnalyzers | Included in the .NET SDK | CA rules: security, reliability, performance, design |
| Roslynator | NuGet package + VS extension | Extra refactoring diagnostics and simplifications |
| dotnet-format | `dotnet tool install -g dotnet-format` (built into SDK 6+ as `dotnet format`) | Enforces `.editorconfig` — run in CI to block non-compliant PRs |

CI must run `dotnet format --verify-no-changes` so formatting violations fail the build
before review. Before finishing a change, run `dotnet build` and `dotnet format
--verify-no-changes` locally if a .NET SDK is available, and report the result.
