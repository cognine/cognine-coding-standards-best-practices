# ASP.NET Core MVC Coding Standards — Claude Plugin

This plugin encodes *Cognine's ASP.NET Core MVC Coding Standards & Best Practices*
(AzureApps Practice, v1.0, plus the October 2026 addendum — .NET 10 LTS baseline) as rules
Claude actively follows and enforces while writing and reviewing MVC code.

**v1.1.0** adds the October 2026 addendum: .NET 10 / C# 14 platform baseline and ASP.NET Core 10
migration review, analyzer baseline and suppression rules, ProblemDetails and OpenAPI, async and
cancellation, EF Core 10 data access, outbound HTTP resilience, rate limiting, OpenTelemetry,
security hardening, and the new PR checklist. All v1.0 rules are unchanged.

**v1.1.1** shortens the plugin and skill descriptions to meet marketplace upload limits
(plugin description ≤ 500 characters, skill descriptions ≤ 1024 characters with no XML-like tags).
No rules changed.

**v1.1.2** removes the `/mvc-scaffold` and `/mvc-selftest` commands and the bundled
`tests/` self-test script. No skills or hooks changed.

It's a standalone plugin, built in the same shape as the `csharp-coding-standards` and
`efcore-coding-standards` plugins, and scoped to ASP.NET Core MVC concerns: the Clean
Architecture project split, Service Layer / Thin Controller / ViewModel patterns, the
middleware pipeline, Razor views, and MVC-specific security. It works alongside those two
plugins if you install all three.

It has three parts:

- **Skills** — guidance Claude consults *proactively* while writing, generating, or reviewing
  MVC code. Skills shape what Claude produces in the first place.
- **Hooks** — Python scripts that run on specific tool calls (`git commit`, `git checkout -b`,
  `git push`, `dotnet add package`/`reference`, writing or editing `.cs`, `.cshtml`, `.csproj`,
  `appsettings*.json`) and **block** the call when it violates the standard. They are the
  backstop for mistakes that are expensive and easy to miss in review — auth middleware in the
  wrong order, a controller reaching into the DbContext, a password in `appsettings.json`.
- **Commands** — `/mvc-review`, `/mvc-feature`, `/mvc-upgrade-net10`.

## Layout

```
aspnet-mvc-coding-standards/
├── .claude-plugin/
│   └── plugin.json
├── skills/
│   ├── mvc-project-structure/SKILL.md
│   ├── mvc-naming-conventions/SKILL.md
│   ├── mvc-comments-documentation/SKILL.md
│   ├── mvc-architecture-design/SKILL.md
│   ├── mvc-controllers-viewmodels/SKILL.md
│   ├── mvc-middleware-pipeline/SKILL.md
│   ├── mvc-approved-libraries/SKILL.md
│   ├── mvc-linting-formatting/SKILL.md
│   ├── mvc-branching-strategy/SKILL.md
│   ├── mvc-unit-testing/SKILL.md
│   ├── mvc-security-practices/SKILL.md
│   ├── mvc-health-observability/SKILL.md
│   ├── mvc-platform-baseline/SKILL.md      (new in 1.1)
│   ├── mvc-async-concurrency/SKILL.md      (new in 1.1)
│   ├── mvc-efcore-data-access/SKILL.md     (new in 1.1)
│   ├── mvc-http-resilience/SKILL.md        (new in 1.1)
│   └── mvc-rate-limiting/SKILL.md          (new in 1.1)
├── hooks/
│   ├── hooks.json
│   └── scripts/
│       ├── _common.py                    (shared payload parsing; fail-open runner)
│       ├── check_commit_message.py
│       ├── check_branch_name.py
│       ├── check_protected_branches.py
│       ├── check_approved_libraries.py
│       ├── check_csproj_rules.py
│       ├── check_security_practices.py
│       ├── check_mvc_antipatterns.py
│       ├── check_pipeline_order.py
│       ├── check_file_header.py
│       ├── check_platform_baseline.py    (new in 1.1)
│       └── check_async_dataaccess.py     (new in 1.1)
├── commands/
│   ├── mvc-review.md     (/mvc-review — full standards audit of current changes)
│   ├── mvc-feature.md    (/mvc-feature <Entity> — compliant CRUD slice across all layers)
│   └── mvc-upgrade-net10.md (/mvc-upgrade-net10 — review-driven upgrade to .NET 10 LTS)
└── README.md
```

## Standard → plugin component map

| Standard area | Component | Type |
|---|---|---|
| Service Layer baseline, CQRS optional | `mvc-architecture-design` | Skill |
| Clean Architecture projects & folder structure | `mvc-project-structure` (skill) + `check_csproj_rules.py` (reference direction) + `check_mvc_antipatterns.py` (layer purity, migrations) | Skill + Hooks |
| Naming conventions | `mvc-naming-conventions` | Skill |
| File header / Razor view comments | `mvc-comments-documentation` (skill) + `check_file_header.py` | Skill + Hook |
| XML docs, inline comments, TODOs | `mvc-comments-documentation` | Skill |
| SOLID, Service Layer, Repository, DI, CQRS | `mvc-architecture-design` (skill) + `check_mvc_antipatterns.py` (service locator) | Skill + Hook |
| Thin Controller, ViewModel | `mvc-controllers-viewmodels` (skill) + `check_mvc_antipatterns.py` | Skill + Hook |
| Middleware & pipeline, filters | `mvc-middleware-pipeline` (skill) + `check_pipeline_order.py` | Skill + Hook |
| Approved libraries / prohibited list | `mvc-approved-libraries` (skill) + `check_approved_libraries.py` + `check_mvc_antipatterns.py` (WebClient/HttpWebRequest) | Skill + Hooks |
| .editorconfig, nullable, CPM, analysers | `mvc-linting-formatting` (skill) + `check_csproj_rules.py` | Skill + Hook |
| Branching, commits, PR requirements | `mvc-branching-strategy` (skill) + `check_branch_name.py` + `check_commit_message.py` + `check_protected_branches.py` | Skill + Hooks |
| Unit testing conventions & coverage | `mvc-unit-testing` | Skill |
| Security practices | `mvc-security-practices` (skill) + `check_security_practices.py` | Skill + Hook |
| Health checks & observability | `mvc-health-observability` (skill) + `check_mvc_antipatterns.py` (logging rules) | Skill + Hook |
| General review / new feature | `/mvc-review`, `/mvc-feature` | Commands |
| .NET 10 LTS baseline, C# 14 / LangVersion, ASP.NET Core 10 migration items | `mvc-platform-baseline` (skill) + `check_platform_baseline.py` + `/mvc-upgrade-net10` | Skill + Hook + Command |
| Analyzer baseline & suppressions | `mvc-linting-formatting` (skill) + `check_csproj_rules.py` (AnalysisLevel) + `check_platform_baseline.py` (suppressions) | Skill + Hooks |
| API error handling (ProblemDetails) & OpenAPI | `mvc-middleware-pipeline` (skill) + `check_pipeline_order.py` + `check_platform_baseline.py` (WithOpenApi) + `check_security_practices.py` (error leakage) | Skill + Hooks |
| Async, cancellation & concurrency | `mvc-async-concurrency` (skill) + `check_async_dataaccess.py` | Skill + Hook |
| EF Core 10 data access & performance | `mvc-efcore-data-access` (skill) + `check_async_dataaccess.py` (SaveChanges in loops) + `check_approved_libraries.py` (EF version alignment) | Skill + Hooks |
| Outbound HTTP & resilience | `mvc-http-resilience` (skill) + `check_mvc_antipatterns.py` (no manual HttpClient) | Skill + Hook |
| Rate limiting & abuse protection | `mvc-rate-limiting` (skill) + `check_pipeline_order.py` (UseRateLimiter placement) | Skill + Hook |
| OpenTelemetry & trace context | `mvc-health-observability` | Skill |
| Security hardening additions | `mvc-security-practices` (skill) + `check_security_practices.py` | Skill + Hook |
| New PR review checklist | `mvc-branching-strategy` (skill) + `/mvc-review` | Skill + Command |

## What each hook actually does

| Hook script | Fires on | Blocks when |
|---|---|---|
| `check_commit_message.py` | `git commit` (incl. heredoc `-m "$(cat <<'EOF' …)"`) | Subject isn't `<TICKET>: <type>: <description>`, exceeds 72 chars, uses a type outside feat/fix/refactor/test/chore/docs/perf, is a placeholder ("fix bug", "minor changes"), or starts in past tense ("added …"). |
| `check_branch_name.py` | `git checkout -b`, `git switch -c`, `git branch <n>`, `git branch -m` | Name isn't `feature/JIRA-{id}-…`, `bugfix/BUG-{id}-…`, `hotfix/HF-{id}-…`, or `release/v{x}.{y}.{z}`. |
| `check_protected_branches.py` | `git commit`, `git push` | Committing while on `main`/`develop`, or pushing to them directly. Tag pushes are allowed. |
| `check_approved_libraries.py` | `dotnet add package`, `.csproj` / `Directory.Packages.props` edits | Package is prohibited (EF6, log4net, NLog, legacy ASP.NET MVC 5, Newtonsoft.Json without justification), an approved package is pinned below its approved minimum, or EF Core packages are on different major versions. Unlisted packages pass with a "needs security & licence review" note. |
| `check_csproj_rules.py` | `.csproj` edits, `dotnet add … reference/package` | A project reference points the wrong way (e.g. Application → Infrastructure); Domain/Application pulls in EF Core or ASP.NET Core; a new `.csproj` lacks the mandatory nullable/`AnalysisLevel` settings (and no `Directory.Build.props` supplies them); an inline `Version=` is used while CPM is on. |
| `check_security_practices.py` | `.cs`, `.cshtml`, `.razor`, `appsettings*.json`, `.config`, `*.yml`/`*.yaml`, Dockerfile writes | Hardcoded secret / connection-string password; SQL built by concatenation or interpolation; `FromSqlRaw($"…")`; `asp-antiforgery="false"`; `[IgnoreAntiforgeryToken]` outside `[ApiController]`; `Html.BeginForm` without a token; a POST/PUT/PATCH/DELETE MVC action missing `[ValidateAntiForgeryToken]`; auth cookie not HttpOnly or not `SecurePolicy.Always`. ; `RequireHttpsMetadata = false` outside Development; antiforgery disabled globally; CSP `unsafe-inline`/`unsafe-eval` without a `csp-exception` note; cleared forwarded-header trust lists; exception details returned to clients; literal secrets in pipeline YAML or Dockerfile `ENV`/`ARG`. |
| `check_mvc_antipatterns.py` | `.cs`, `.cshtml` writes | Controller uses DbContext/repository/`IUnitOfWork`/SQL/SMTP/Infrastructure; controller/ViewModel/view uses domain entities, or a view's `@model` is a DTO; Domain uses EF/ASP.NET; Application uses EF/HTTP/SqlClient/service locator; `WebClient`/`HttpWebRequest`/`new HttpClient` (non-test); interpolated log messages; static `Log.*` outside `Program.cs`; any edit under `Migrations/`. |
| `check_pipeline_order.py` | `Program.cs` writes | Any inversion of the required middleware order (flagging the CRITICAL Routing → Authentication → Authorization rule; `UseExceptionHandler`/`UseStatusCodePages` before HSTS/HTTPS; `UseRateLimiter` after `UseRouting`), or `builder.Services` registrations after `builder.Build()`. |
| `check_platform_baseline.py` | `.csproj`, `Directory.Build.props`, `.editorconfig`, `.cs` writes | Project on .NET 6/7 or older; **new** project on .NET 8/9 without a `framework-exception: WORK-123` comment; `LangVersion` latest/latestMajor/preview or preview features; `<NoWarn>`, `severity = none`, `#pragma warning disable`, or `SuppressMessage` without a work-item justification; deprecated/obsolete ASP.NET Core 10 APIs (`WithOpenApi`, `AddRazorRuntimeCompilation`, `WebHostBuilder`, `WebHost.CreateDefaultBuilder`, `IWebHost`). Existing .NET 8/9 projects get an upgrade-plan note. |
| `check_async_dataaccess.py` | `.cs` writes (request code; tests, `Program.cs`, migrations exempt) | `.Result` / `.Wait()` / `GetAwaiter().GetResult()` / `Task.WaitAll`; `async void` (except event handlers); `Task.Run` in controllers/Application/Infrastructure (hosted services exempt); fire-and-forget `_ = XxxAsync(...)`; `SaveChanges`/`SaveChangesAsync` inside a loop. |
| `check_file_header.py` | New `.cs` / Razor view files (Write) | `.cs` file lacks the file header (File, Layer, Author/Created, Summary); a view lacks the `@* View / Model / Purpose *@` block. Migrations, generated files, `_ViewImports`, `_ViewStart` are exempt. |

All hooks **fail open** on malformed or unexpected input, and every blocking message names the
violated section and shows how to fix it, so Claude can self-correct and retry without manual
intervention in the common case. The Newtonsoft exception is the only override: after the user
confirms a third-party dependency needs it, Claude re-runs with `NEWTONSOFT_JUSTIFIED=1` or adds
a `<!-- newtonsoft-justified: reason -->` comment.

The security and anti-pattern hooks are deliberately **heuristic** — fast, local guardrails,
not a replacement for SonarLint/SAST in CI or a human PR review. Edit-tool calls only expose
the replacement snippet, so whole-file checks (header, `Html.BeginForm`, nullable settings)
run on full writes only.

## Checking what is loaded

Inside Claude Code you can inspect the plugin: `/plugin` shows the installed plugin, `/hooks`
lists the registered hooks, and typing `/` lists the available commands.

## Requirements

- Python 3.8+ on the PATH as `python3` (hooks use only the standard library).
- `git` on the PATH for `check_protected_branches.py` (it fails open without it).

## Installing

1. Copy this `aspnet-mvc-coding-standards/` folder into your Claude Code plugins directory (or
   add it to your team's internal plugin marketplace).
2. Enable the plugin for the ASP.NET Core MVC repo(s) you want it applied to.
3. Skills load automatically when relevant; hooks run automatically on matching tool calls.
4. For an existing .NET 6/7/8/9 application, run `/mvc-upgrade-net10` for an assessment and plan.
5. Run `/mvc-review` on any branch for a full standards audit, or `/mvc-feature Department` to
   add a compliant CRUD feature.

## Maintaining this plugin

If the standards are revised (a new approved library, a changed coverage floor, a new
pipeline step), update the matching `SKILL.md` **and**, if the change affects an automated
check, the matching script in `hooks/scripts/` (e.g. `APPROVED_MIN` in
`check_approved_libraries.py`, `STEPS` in `check_pipeline_order.py`). The skill is what Claude
reads to do the right thing by default; the hook is what catches it if that doesn't happen.
