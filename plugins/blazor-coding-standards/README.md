# Blazor Coding Standards — Claude Plugin

This plugin encodes *Cognine's Blazor (Server & WebAssembly) Coding Standards & Best Practices*
(AzureApps Practice, v1.0) as rules Claude actively follows and enforces while writing and
reviewing Blazor code. It is built in the same shape as the `aspnet-mvc-coding-standards` plugin
and works alongside it (and the `csharp-coding-standards` / `efcore-coding-standards` plugins).

It has four parts:

- **Skills** — guidance Claude consults automatically while writing or reviewing Blazor code.
- **Hooks** — Python scripts that run before Claude's tool calls and **block** a change that
  violates the standard, with a message explaining the fix.
- **Commands** — `/blazor-review`, `/blazor-scaffold`, `/blazor-component`, `/blazor-feature`,
  `/blazor-selftest`.
- **Self-test** — `tests/validate_plugin.py` checks every skill, hook and command at once.

## Layout

```
blazor-coding-standards/
├── .claude-plugin/
│   └── plugin.json
├── skills/
│   ├── blazor-hosting-models/SKILL.md
│   ├── blazor-project-structure/SKILL.md
│   ├── blazor-naming-conventions/SKILL.md
│   ├── blazor-comments-documentation/SKILL.md
│   ├── blazor-component-lifecycle/SKILL.md
│   ├── blazor-component-design/SKILL.md
│   ├── blazor-rendering-performance/SKILL.md
│   ├── blazor-forms-validation/SKILL.md
│   ├── blazor-state-management/SKILL.md
│   ├── blazor-js-interop/SKILL.md
│   ├── blazor-error-handling/SKILL.md
│   ├── blazor-dependency-injection/SKILL.md
│   ├── blazor-approved-libraries/SKILL.md
│   ├── blazor-branching-strategy/SKILL.md
│   ├── blazor-unit-testing/SKILL.md
│   └── blazor-security-practices/SKILL.md
├── hooks/
│   ├── hooks.json
│   └── scripts/
│       ├── _common.py                     (payload parsing, whole-file edit view, fail-open runner)
│       ├── check_commit_message.py
│       ├── check_branch_name.py
│       ├── check_protected_branches.py
│       ├── check_approved_libraries.py
│       ├── check_layer_and_di.py
│       ├── check_file_header.py
│       ├── check_component_design.py
│       ├── check_component_lifecycle.py
│       └── check_blazor_security.py
├── commands/
│   ├── blazor-review.md     (/blazor-review — full standards audit of current changes)
│   ├── blazor-scaffold.md   (/blazor-scaffold <Solution> — new Blazor project in Clean Architecture)
│   ├── blazor-component.md  (/blazor-component <Name> <Folder> — component + code-behind + bUnit tests)
│   ├── blazor-feature.md    (/blazor-feature <Entity> — pages, components, state, client service, tests)
│   └── blazor-selftest.md   (/blazor-selftest — validate every skill, hook and command at once)
├── tests/
│   └── validate_plugin.py
└── README.md
```

## Standard → plugin component map

| Standard area | Component | Type |
|---|---|---|
| Introduction; hosting models (Server vs WASM) | `blazor-hosting-models` | Skill |
| Project and folder layout | `blazor-project-structure` (skill) + `check_layer_and_di.py` + `/blazor-scaffold` | Skill + Hook + Command |
| Naming conventions | `blazor-naming-conventions` (skill) + `check_component_design.py` (On… callbacks, injected names) | Skill + Hook |
| File header | `blazor-comments-documentation` (skill) + `check_file_header.py` | Skill + Hook |
| XML docs on parameters and callbacks | `blazor-comments-documentation` (skill) + `check_component_design.py` | Skill + Hook |
| Inline comments for lifecycle/rendering | `blazor-comments-documentation` | Skill |
| Component lifecycle | `blazor-component-lifecycle` (skill) + `check_component_lifecycle.py` | Skill + Hook |
| Single responsibility, code-behind | `blazor-component-design` (skill) + `check_component_design.py` (size notes) + `/blazor-component` | Skill + Hook + Command |
| EventCallback vs Action; @key | `blazor-component-design` (skill) + `check_component_design.py` | Skill + Hook |
| ShouldRender, StateHasChanged, Virtualize | `blazor-rendering-performance` (skill) + `check_component_lifecycle.py` (InvokeAsync) | Skill + Hook |
| EditForm, form code-behind, custom inputs | `blazor-forms-validation` (skill) + `check_component_design.py` (no plain form) | Skill + Hook |
| State management (local, AppState, Fluxor, CascadingValue) | `blazor-state-management` (skill) + `check_layer_and_di.py` (Scoped state) + `check_component_lifecycle.py` (unsubscribe) | Skill + Hooks |
| JavaScript interop | `blazor-js-interop` (skill) + `check_component_lifecycle.py` | Skill + Hook |
| ErrorBoundary; loading/empty/error states | `blazor-error-handling` (skill) + `check_blazor_security.py` (no exception text in UI) | Skill + Hook |
| Dependency injection lifetimes | `blazor-dependency-injection` (skill) + `check_layer_and_di.py` | Skill + Hook |
| Approved libraries | `blazor-approved-libraries` (skill) + `check_approved_libraries.py` | Skill + Hook |
| Branching, commits, PR requirements | `blazor-branching-strategy` (skill) + `check_branch_name.py` + `check_commit_message.py` + `check_protected_branches.py` | Skill + Hooks |
| bUnit testing and coverage | `blazor-unit-testing` (skill) + `/blazor-component`, `/blazor-feature` | Skill + Commands |
| Security (two-layer authorization, circuit security, sensitive data) | `blazor-security-practices` (skill) + `check_blazor_security.py` | Skill + Hook |
| Review / scaffold / generate / self-check | `/blazor-review`, `/blazor-scaffold`, `/blazor-component`, `/blazor-feature`, `/blazor-selftest` | Commands |

## What each hook actually does

| Hook script | Fires on | Blocks when |
|---|---|---|
| `check_commit_message.py` | `git commit` | Subject isn't `TICKET: type: description`, is over 72 chars, uses an unknown type, is vague, or is past tense. |
| `check_branch_name.py` | `git checkout -b`, `git switch -c`, `git branch` | Name isn't `feature/JIRA-…`, `bugfix/BUG-…`, `hotfix/HF-…` (or the standard `release/vX.Y.Z`). |
| `check_protected_branches.py` | `git commit`, `git push` | Committing on, or pushing to, `main` / `develop`. |
| `check_approved_libraries.py` | `dotnet add package`, `.csproj` / `Directory.Packages.props` edits | An approved package below its minimum (MudBlazor 6.0, Blazored.FluentValidation 2.1, Blazored.LocalStorage 4.0, Blazored.SessionStorage 2.0, Fluxor 5.0, bUnit 1.26, Serilog.Extensions.Logging 7.0, Append.Blazor.Printing 2.0), or `Microsoft.AspNetCore.Components.Authorization` not matching the target .NET major. Unlisted packages get a review note. |
| `check_layer_and_di.py` | `.csproj`, `dotnet add reference`, `.razor`/`.cs` writes | A Blazor project references Infrastructure (without a documented `composition-root` exception); a component injects a DbContext, `IDbContextFactory`, repository or `IUnitOfWork` or imports Infrastructure; a state service or DbContext is registered as Singleton. |
| `check_file_header.py` | New `.razor` / `.razor.cs` files | Header block missing (File, Layer, Author/Created, Summary), or a routable page lacks `Route`. `_Imports.razor` exempt. |
| `check_component_design.py` | `.razor` / `.razor.cs` / component `.cs` writes | Event parameter typed `Action`/`Func…Task`; `EventCallback` not named `On…` (`…Changed` binding callbacks exempt); `[Parameter]`/`[CascadingParameter]` without an XML summary; `@foreach` markup without `@key` (`<option>` exempt); plain `<form>`; underscore-named injected service. Notes (not blocks) for components over ~200 lines or `@code` blocks over ~30 lines. |
| `check_component_lifecycle.py` | `.razor` / `.razor.cs` / component `.cs` writes | `+=` subscription without `-=`; `Dispose`/`DisposeAsync` without `@implements`; JS module not disposed; `DotNetObjectReference` not disposed; JS interop in `OnInitialized`/`OnParametersSet`; global JS functions on `IJSRuntime` (only `"import"` allowed); `StateHasChanged()` in timer/hub/elapsed callbacks without `InvokeAsync`. |
| `check_blazor_security.py` | `.cs`, `.razor`, `appsettings*.json` writes | `DetailedErrors = true`; `MapBlazorHub()` without `RequireAuthorization()` (or a documented `anonymous-hub` exception); tokens/passwords written to plain browser storage; exception rendered in `ErrorContent`; `ex.Message` from `catch (Exception ex)` shown in UI; hardcoded secrets (incl. WASM `wwwroot/appsettings.json`). |

### How the component hooks see your code

Blazor rules often need the whole component — "this `+=` has no `-=` in `Dispose`". So for an
edit, the hooks apply it to the file on disk to see the **whole resulting file**, read the
component's `.razor` and `.razor.cs` **together**, and block only violations the edit
**introduces**. An edit is never blamed for problems that already existed elsewhere in the file;
run `/blazor-review` to find those.

All hooks **fail open** on malformed input, and every blocking message names the rule and the fix.
The documented exception markers — always with a work item, after the user confirms — are:
`<!-- composition-root: WORK-123 reason -->` (Blazor Server project that must wire Infrastructure)
and `// anonymous-hub: WORK-123 reason` (approved anonymous Blazor hub).

## Checking all skills, hooks and commands at once

```
python3 tests/validate_plugin.py            # summary + any failures
python3 tests/validate_plugin.py --verbose  # also lists every passing check
```

or type `/blazor-selftest` inside Claude Code. It exits 0 only if everything passes:

| Part | What it checks |
|---|---|
| Structure | `plugin.json` valid and its description ≤ 500 characters; every skill's name matches its folder, description ≤ 1024 characters with no XML-like `<tags>` (marketplace upload limits); `hooks.json` valid, every script exists, compiles and is registered; every command has a description; every `blazor-…` reference resolves; the README lists every skill, hook and command. |
| Hook wiring | Runs each hook as `hooks.json` declares it on harmless and malformed input — all must allow (fail-open). |
| Hook behaviour | Known-good and known-bad inputs for every rule, including whole-file edits and `.razor`/`.razor.cs` siblings. |
| Skill samples | Every compliant code sample in the skills is fed through every file hook — none may be blocked, so hooks never contradict the skills. |

When you add a rule to a hook, add a good and a bad case in `build_cases()`.

## Notes on the source document

The skills follow the document, with these corrections so the code works as written:

- The protected-storage types are `ProtectedLocalStorage` / `ProtectedSessionStorage` (the document
  says `IProtectedLocalStorage`); they encrypt with ASP.NET Core Data Protection.
- `||` is used where the document's authorization sample shows box-drawing characters.
- The custom `CurrencyInput` sample adds the `BuildRenderTree` override it needs to render.
- The async bUnit sample uses a `TaskCompletionSource` so the loading state is observable, and calls
  `WaitForState`/`WaitForAssertion` synchronously as in bUnit 1.x.
- Circuit-security samples keep the document's `AddServerSideBlazor`/`MapBlazorHub` style and add
  the .NET 8+ `AddRazorComponents().AddInteractiveServerComponents()` equivalent.
- The document's GitFlow table lists main/develop/feature/bugfix/hotfix; the standard
  `release/vX.Y.Z` branch is also accepted.

## Requirements

- Python 3.8+ on the PATH as `python3` (standard library only).
- `git` on the PATH for `check_protected_branches.py` (fails open without it).

## Installing

1. Copy `blazor-coding-standards/` into your Claude Code plugins directory or add it to your
   internal plugin marketplace.
2. Enable it for your Blazor repositories.
3. Run `/blazor-selftest` once to confirm everything is wired correctly.
4. Use `/blazor-review` before PRs, `/blazor-component` and `/blazor-feature` to generate
   compliant code, and `/blazor-scaffold` for new projects.
