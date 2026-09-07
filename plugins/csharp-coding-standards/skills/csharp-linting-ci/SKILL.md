---
name: csharp-linting-ci
description: Cognine's C# linting, analyser, and CI enforcement setup - required .editorconfig settings, mandatory .csproj analysis properties (Nullable, TreatWarningsAsErrors, AnalysisLevel, StyleCop/SonarAnalyzer), and the CI pipeline gates (format check, build, test, coverage gate). Use this skill whenever creating or editing a .editorconfig, .csproj/.props file, or CI pipeline (YAML) for a C#/.NET project, or when the user asks how warnings/formatting/coverage are enforced.
---

# Cognine C# Linting, Hinting & Automated Formatting

Source: Cognine C# Coding Standards & Best Practices Guide, AzureApps Practice, v1.0, Section 5.

## 5.1 `.editorconfig`

Every solution must have a single `.editorconfig` at the solution root so formatting is
consistent across every developer's IDE and CI, regardless of personal settings.

```ini
root = true

[*]
charset = utf-8
end_of_line = crlf
trim_trailing_whitespace = true
insert_final_newline = true

[*.cs]
indent_style = space
indent_size = 4
dotnet_sort_system_directives_first = true
dotnet_separate_import_directive_groups = true
csharp_new_line_before_open_brace = all
csharp_prefer_braces = true:warning
dotnet_naming_rule.private_field.symbols = private_fields
dotnet_naming_rule.private_field.style = underscore_camel_case
dotnet_naming_rule.private_field.severity = warning
```

If a project is missing an `.editorconfig`, create one with (at minimum) the settings above
before writing further C# in that project.

## 5.2 Project file — analysis enforcement

Every `.csproj` must include:

```xml
<PropertyGroup>
  <Nullable>enable</Nullable>
  <ImplicitUsings>enable</ImplicitUsings>
  <TreatWarningsAsErrors>true</TreatWarningsAsErrors>
  <AnalysisLevel>latest</AnalysisLevel>
  <EnforceCodeStyleInBuild>true</EnforceCodeStyleInBuild>
</PropertyGroup>

<ItemGroup>
  <PackageReference Include="StyleCop.Analyzers" Version="1.2.*">
    <PrivateAssets>all</PrivateAssets>
    <IncludeAssets>runtime; build; native; contentfiles; analyzers</IncludeAssets>
  </PackageReference>
  <PackageReference Include="SonarAnalyzer.CSharp" Version="9.*" />
</ItemGroup>
```

When scaffolding a new C# project, add these settings immediately — don't leave nullable
reference types or analysers off "for now."

## 5.3 Treat analyser warnings as blocking

With `TreatWarningsAsErrors=true`, warnings like the ones below **fail the build**, not just
show up as hints — treat every one of them as something to actually fix, not suppress:

| Code | Meaning |
|---|---|
| `CS8600` | Converting a null literal or possibly-null value to a non-nullable type |
| `CS8602` | Dereference of a possibly-null reference |
| `CS8618` | Non-nullable property must contain a non-null value on exit |
| `IDE0059` | Unnecessary assignment of a value |
| `SA1309` | Field must not begin with an underscore per StyleCop config mismatch — reconcile with the `_camelCase` private-field rule in `csharp-naming-conventions` rather than fighting the analyser |
| `CA1062` | Public method must validate its arguments (this is exactly the guard-clause rule in `csharp-architecture-design`) |

If a warning must be suppressed, it needs a documented `#pragma warning disable CSxxxx //
reason` comment explaining why — never a bare, unexplained suppression.

## 5.4 CI formatting & analysis gates

```yaml
- name: Restore
  run: dotnet restore

- name: Format Check    # fails if any file needs formatting
  run: dotnet format --verify-no-changes --severity warn

- name: Build            # TreatWarningsAsErrors=true blocks here
  run: dotnet build --no-restore -c Release

- name: Test
  run: dotnet test --no-build --collect:"XPlat Code Coverage"

- name: Coverage Gate    # fails if coverage < 80%
  run: |
    reportgenerator -reports:coverage.xml -targetdir:coverage \
      -reporttypes:TextSummary
    awk '/Line coverage/{if($3+0 < 80){exit 1}}' coverage/Summary.txt
```

When adding or editing a CI pipeline for a C#/.NET repo, include all four gates above in this
order: restore → format check → build → test → coverage gate. See `csharp-unit-testing` for
the per-layer coverage minimums that back the coverage gate.
