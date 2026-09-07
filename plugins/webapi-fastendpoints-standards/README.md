# Web API & FastEndpoints Standards Plugin

A Claude Code plugin that enforces **Cognine's Web API & FastEndpoints
Coding Standards** (AzureApps Practice, v1.0, 26-Mar-2026) while Claude
writes or reviews ASP.NET Core Web API and FastEndpoints code.

It packages the standards document into three kinds of building blocks:

- **Skills** — proactive guidance Claude follows while working, covering
  architecture, naming, documentation, controllers, FastEndpoints,
  request/response design, middleware, validation, caching, OpenAPI,
  approved libraries, security, observability, git workflow, and testing.
- **Hooks** — mechanical, automatic checks that run as Claude works and
  block or flag clear-cut violations in real time.
- **Commands** — guided, multi-step workflows for a full standards audit,
  pre-PR preparation, and the (explicitly higher-risk) migration between
  Controllers and FastEndpoints.

## Installation

Copy this plugin into your Claude Code plugin directory (or install it
via your organization's plugin marketplace, if configured), then enable
it for a project. Claude Code discovers `.claude-plugin/plugin.json`,
loads the skills automatically based on their `description` triggers,
registers the hooks in `hooks/hooks.json`, and exposes the slash commands
under `commands/`.

The hooks are Python 3 scripts, run as subprocesses by Claude Code.
Python 3 must be available on `PATH` for hook enforcement to work; if it
isn't, hooks fail open (they don't block anything) rather than breaking
your workflow, but you'll lose the automatic checks.

## What's enforced automatically (hooks)

| Hook | Trigger | Behavior |
|---|---|---|
| `approved_packages_guard` | `dotnet add package`, `.csproj` edits | **Blocks** packages pinned below their documented minimum version, and referencing both Swashbuckle and FastEndpoints.Swagger in one project. **Warns** (non-blocking) for packages not on the approved list. |
| `secrets_scanner` | Any file write/edit | **Blocks** high-confidence hardcoded secrets: literal connection-string passwords, secret-like field literals, private key blocks, AWS access keys. |
| `logging_antipattern_guard` | `.cs` file write/edit | **Blocks** interpolated/concatenated strings passed to `ILogger` calls, and static `Log.*` calls outside `Program.cs`. |
| `git_workflow_guard` | Bash `git` commands | **Blocks** non-conforming branch names, malformed/oversized commit messages, and direct commits or pushes to `main`/`develop`. |
| `mixed_approach_guard` | New Controller/Endpoint file | **Warns** (never blocks) when a project mixes Controllers and FastEndpoints styles. |
| `middleware_order_check` | `Program.cs` write/edit | **Flags** (after the fact) common ordering mistakes: routing/authentication/authorization/exception-handling out of order. |

These hooks run *inside Claude Code*, intercepting Claude's own tool
calls during a session — they are not Git server hooks and don't affect
commits made outside Claude Code. They're intentionally conservative:
every hook fails open (allows the action) on unexpected input rather than
risk blocking a legitimate change because of a bug in the check itself.

## Commands

| Command | Purpose |
|---|---|
| `/standards-review [path]` | Full audit of a project (or path) against every standard, producing a findings report. |
| `/prep-pr` | Step-by-step pre-merge checklist: branch, commits, secrets, libraries, breaking changes, tests, PR description. |
| `/migrate-to-fastendpoints [area]` | Guided, safety-checked workflow for migrating between Controllers and FastEndpoints — the standards' one explicitly called-out risky action. |

## Skills

Each skill lives in its own folder under `skills/` and is loaded by
Claude Code automatically when its topic is relevant:
`architecture-and-structure`, `naming-conventions`,
`documentation-standards`, `web-api-controllers`, `fastendpoints-repr`,
`request-response-design`, `middleware-pipeline`, `validation-strategy`,
`caching-strategies`, `openapi-swagger`, `approved-libraries`,
`security-practices`, `observability-logging`, `git-workflow`,
`testing-conventions`.

## Source

Based on *Web API & FastEndpoints Coding Standards — Cognine | AzureApps
Practice | v1.0* (26-Mar-2026). If the source document is updated, update
the relevant `SKILL.md` file(s) and any affected hook logic to match.

## Notes and limitations

- Hooks work on best-effort static analysis of the text Claude is about
  to write or the command it's about to run. They are a safety net for
  the most mechanical rules, not a replacement for the CI-enforced checks
  the standards document itself calls for (NetArchTest architecture
  tests, code coverage gates, PR review).
- The approved-libraries list is intentionally treated as a curated list,
  not an exhaustive allowlist — packages not on it produce a warning, not
  a block.
- `git_workflow_guard` inspects the Bash command text Claude runs; it
  doesn't replace real server-side branch protection on your Git host.
