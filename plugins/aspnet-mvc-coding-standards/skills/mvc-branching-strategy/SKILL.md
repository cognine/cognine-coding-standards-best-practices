---
name: mvc-branching-strategy
description: Cognine's GitFlow branching for ASP.NET Core MVC (main, develop, feature/JIRA-id-desc, bugfix/BUG-id-desc, hotfix/HF-id-desc, release/vX.Y.Z), the commit message format TICKET: type: present-tense description (max 72 chars; feat, fix, refactor, test, chore, docs, perf), never committing or pushing directly to main or develop, Pull Request requirements (2 approvals incl. a senior, green CI, no new SonarLint critical/high, coverage baseline, no secrets), and the platform and modernisation PR review checklist. Use whenever creating a branch, writing a commit message, committing, pushing, or preparing or reviewing a PR. Complements the branch-name, commit-message and protected-branch hooks.
---

# Cognine ASP.NET Core MVC — Branching & Merging Standards

Companion hooks: `check_branch_name.py` (branch creation), `check_commit_message.py`
(commit messages), and `check_protected_branches.py` (blocks committing on, or pushing to,
`main`/`develop`).

## GitFlow strategy

| Branch | Naming pattern | Purpose & rules |
|---|---|---|
| main | `main` | Reflects production exactly. Protected — no direct push. Changes arrive via tagged release branches. |
| develop | `develop` | Integration branch — always deployable to QA. Protected — PRs only. |
| Feature | `feature/JIRA-{id}-{short-desc}` | One ticket per branch. Branch from `develop`. Delete after merge. One logical change. |
| Bug Fix | `bugfix/BUG-{id}-{short-desc}` | Non-critical defect. Branch from `develop`. **Must include a regression test.** |
| Hotfix | `hotfix/HF-{id}-{short-desc}` | Critical production fix. Branch from `main`. Merge back to **BOTH** `main` AND `develop`. |
| Release | `release/v{major}.{minor}.{patch}` | Release prep. Branch from `develop`. Bug fixes only, no new features. Delete after tagging. |

The ticket prefix matches the branch type: `JIRA-` for feature, `BUG-` for bugfix, `HF-` for
hotfix. `short-desc` is lowercase kebab-case (e.g. `feature/JIRA-1234-employee-search`).

Branch from the right base: `git checkout develop && git pull && git checkout -b feature/...`
(hotfixes from `main`).

## Commit message standards

```
<TICKET>: <type>: <short present-tense description>   (subject ≤ 72 chars)

Optional body — explain WHY if the change is non-obvious.
```

| Type | When to use | Example |
|---|---|---|
| `feat:` | New feature or functionality | `feat: add employee search by department` |
| `fix:` | Bug fix | `fix: null reference on empty leave request` |
| `refactor:` | Restructure, no behaviour change | `refactor: extract salary calc to SalaryCalculator` |
| `test:` | Adding or updating tests | `test: add unit tests for EmployeeService.Create` |
| `chore:` | Dependencies, config, build scripts | `chore: upgrade EF Core from 8.0.1 to 8.0.6` |
| `docs:` | Documentation only | `docs: update README with deployment steps` |
| `perf:` | Performance improvement | `perf: add AsNoTracking to employee list query` |

Worked examples from the standard:

```
JIRA-1234: feat: add paginated employee list with department filter

JIRA-1891: fix: resolve login redirect loop on session timeout

The redirect was caused by FormsAuthentication not clearing
the cookie correctly on SignOut. Fixed by explicitly expiring
the cookie before redirecting.

BUG-567: fix: correct date format on payslip report
JIRA-2201: refactor: simplify leave approval workflow
JIRA-3301: test: add missing tests for LeaveService.Approve
JIRA-4102: chore: upgrade NuGet packages to latest stable versions
```

Rules:
- **Always include the ticket number** — the single most important habit.
- Subject under 72 characters.
- Present tense — "add feature", not "added feature".
- Specific enough to understand without reading the diff; no "fix bug" / "minor changes".
- Non-obvious reason → add a body paragraph (use a second `-m` for the body).
- **Never commit directly to `main` or `develop`** — always via a Pull Request.

If Claude doesn't know the ticket ID, ask the user — never invent one.

## Pull Request requirements

Every PR must satisfy all of these before merge. When asked to prepare a PR, produce a
description that covers each item and explicitly list the ones Claude cannot verify itself.

- [ ] Title follows Conventional Commit format (understandable at a glance).
- [ ] Description references the work item: `Closes JIRA-XXX` or `Fixes BUG-XXX`.
- [ ] Description summarises what changed, why, and any breaking changes.
- [ ] Screenshots / recordings attached for any UI-facing change (views, CSS, JS).
- [ ] At least **2** peer approvals — at least 1 Senior Developer or above.
- [ ] CI fully green: build + all tests + code analysis.
- [ ] No new SonarLint CRITICAL or HIGH issues.
- [ ] Coverage does not drop below the project baseline (Coverlet thresholds in CI).
- [ ] No secrets, credentials, or connection strings in any committed file.

### Platform & modernisation review (append to every PR review)

- [ ] Project targets a supported .NET version — preferably **.NET 10 LTS** for new development.
- [ ] C# language version aligned with the target framework (no `LangVersion` `latest`).
- [ ] Analyzer/code-style rules enforced consistently in CI.
- [ ] API errors use the agreed **ProblemDetails** contract without leaking internal details.
- [ ] OpenAPI generated/maintained for API endpoints; no new deprecated `WithOpenApi`.
- [ ] **CancellationTokens** propagated through asynchronous I/O calls.
- [ ] No `.Result` / `.Wait()` / `GetAwaiter().GetResult()`, `async void`, or unnecessary
      `Task.Run()` in request-processing code.
- [ ] EF Core queries **bounded, projected, paginated**, free of avoidable N+1.
- [ ] **Set-based** EF Core operations used instead of loading large entity sets to update/delete.
- [ ] Outbound HTTP uses the approved HttpClient/resilience approach with **safe retry** semantics.
- [ ] Public/expensive endpoints protected by an appropriate **rate-limiting** policy.
- [ ] Distributed traces/metrics/logs implemented **without secrets or sensitive data**.
- [ ] Authentication, authorization, antiforgery, security headers, and secret management
      appropriate for the endpoint.
- [ ] If upgrading to .NET 10: framework breaking changes and obsoletions explicitly reviewed.

PR description template:

```markdown
## <type>: <summary>   (e.g. feat: add paginated employee list)

Closes JIRA-XXXX

### What changed
### Why
### Breaking changes
None / <details>

### Screenshots (UI changes)

### Checklist
- [ ] Tests added/updated (bugfix: regression test included)
- [ ] Platform & modernisation review completed (see list above)
- [ ] CI green, no new SonarLint critical/high, coverage ≥ baseline
- [ ] No secrets or connection strings committed
```
