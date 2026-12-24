---
name: blazor-branching-strategy
description: Cognine's GitFlow branching for Blazor projects (main and develop protected, feature/JIRA-id-desc for a new component or page with its bUnit tests in the same branch, bugfix/BUG-id-desc with a regression test, hotfix/HF-id-desc merged to main and develop), Blazor-specific PR rules (visual regression screenshots for component library changes, a deprecation note before removing or changing component parameters), the commit message format TICKET: type: present-tense description under 72 characters, never committing directly to main or develop, and Pull Request requirements (2 approvals incl. a senior, green CI, no new critical/high issues, coverage baseline, no secrets). Use whenever creating a branch, writing a commit message, committing, pushing, or preparing or reviewing a PR in a Blazor project. Complements the branch, commit and protected-branch hooks.
---

# Cognine Blazor — Branching & Merging Standards

Blazor projects follow the standard GitFlow model, plus **Blazor-specific rules**:

- **Component library changes require visual regression screenshots** in the PR.
- **Breaking changes to component parameters require a deprecation note before removal.**

Companion hooks: `check_branch_name.py`, `check_commit_message.py`,
`check_protected_branches.py`.

## GitFlow strategy

| Branch | Naming pattern | Purpose |
|---|---|---|
| main | `main` | Production-ready code. **Protected — no direct push.** |
| develop | `develop` | Integration branch — always deployable to QA. |
| Feature | `feature/JIRA-{id}-{short-desc}` | New component or page. **Include bUnit tests in the same branch.** |
| Bug Fix | `bugfix/BUG-{id}-{short-desc}` | Component bug fix. **Include a regression test.** |
| Hotfix | `hotfix/HF-{id}-{short-desc}` | Critical patch. Merge to **main AND develop**. |

The organisation's standard GitFlow release branch `release/v{major}.{minor}.{patch}` (from
`develop`, bug fixes only) is also accepted by the hook. `short-desc` is lowercase kebab-case.

### Deprecating a component parameter

Never remove or rename a `[Parameter]` in one step. First mark it obsolete and document the
replacement, release, then remove:

```csharp
/// <summary>Deprecated — use <see cref="OnEmployeeSaved"/>. Removal planned for v3.0 (JIRA-1450).</summary>
[Obsolete("Use OnEmployeeSaved instead. Will be removed in v3.0.")]
[Parameter] public EventCallback<int> OnSave { get; set; }
```

…and add a **"Deprecations"** section to the PR description.

## Commit message standards

```
<TICKET>: <type>: <short present-tense description>   (subject < 72 chars)

Optional body — explain WHY when the reason is not obvious.
```

| Prefix | When to use | Example |
|---|---|---|
| `feat:` | New feature or functionality | `JIRA-1234: feat: add employee search component` |
| `fix:` | Bug fix | `BUG-567: fix: null reference in EmployeeCard on missing photo` |
| `refactor:` | Restructure, no behaviour change | `JIRA-2201: refactor: extract pagination into reusable component` |
| `test:` | Adding or updating tests | `JIRA-3301: test: add bUnit tests for ConfirmDialog` |
| `chore:` | Dependencies, config, build | `JIRA-4102: chore: upgrade MudBlazor to 6.11` |
| `docs:` | Documentation only | `JIRA-5001: docs: update component API reference` |
| `perf:` | Performance improvement | `JIRA-6012: perf: add ShouldRender override to DataGrid` |

```
JIRA-1234: feat: add paginated employee list with department filter

BUG-892: fix: prevent null reference when leave request has no approver
The approver field was optional in the UI but the component assumed it was
always populated. Added a null check before accessing approver details.

JIRA-4102: chore: upgrade MudBlazor from 6.8 to 6.11
```

Rules every developer follows:
- **Always include the ticket number** — the single most important habit.
- Subject under 72 characters; present tense ("add", not "added"); no vague messages ("fix bug",
  "minor changes").
- Body paragraph when the reason isn't obvious.
- **Never commit directly to main or develop** — always via a Pull Request.

If Claude doesn't know the ticket ID, it asks — never invents one.

## Pull Request requirements

- [ ] Title references the ticket number and summarises the change clearly.
- [ ] Description: what changed, why, and any breaking changes (incl. deprecated parameters).
- [ ] Screenshots or recordings for any UI or visual change; **visual regression screenshots for
      component library changes**.
- [ ] At least **2** peer approvals — at least 1 Senior Developer.
- [ ] CI fully green: build + all tests (incl. bUnit) + code analysis.
- [ ] No new CRITICAL or HIGH code analysis issues.
- [ ] Coverage not below the project baseline (see `blazor-unit-testing`).
- [ ] No secrets, credentials, or connection strings in any committed file.

PR description template:

```markdown
## <type>: <summary>
Closes JIRA-XXXX

### What changed
### Why
### Breaking changes / Deprecations
None / <parameters deprecated and their replacements>

### Screenshots (UI) / Visual regression (component library)

### Checklist
- [ ] bUnit tests added/updated (bugfix: regression test)
- [ ] CI green, no new critical/high issues, coverage ≥ baseline
- [ ] No secrets committed
```
