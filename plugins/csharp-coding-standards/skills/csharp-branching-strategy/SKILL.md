---
name: csharp-branching-strategy
description: Cognine's Git Flow branching strategy, branch naming patterns (feature/, bugfix/, release/, hotfix/), Conventional Commits message format, branch protection rules, and the pull request checklist (CMMI requirement). Use this skill whenever creating a git branch, writing a commit message, opening a pull request, or reviewing whether a git workflow follows Cognine's standard. This complements the automated hooks that validate branch names and commit messages before the git command runs.
---

# Cognine C# Branching & Merging Standards

Source: Cognine C# Coding Standards & Best Practices Guide, AzureApps Practice, v1.0, Section 6.

Companion hooks (`hooks/scripts/check_branch_name.py` and
`hooks/scripts/check_git_commit_message.py`) validate branch names and commit messages before
the underlying `git` command runs, and block non-conforming ones. This skill is the reference
so you create the branch/commit correctly the first time.

## 6.1 Git Flow branching strategy

| Branch | Pattern | Purpose | Merge target |
|---|---|---|---|
| main | `main` | Production-ready code; tagged on each release | — |
| develop | `develop` | Integration branch — all features merge here | `main` (via release) |
| feature | `feature/{ticket}-{description}` | New features and enhancements | `develop` |
| bugfix | `bugfix/{ticket}-{description}` | Bug fixes during development sprint | `develop` |
| release | `release/{version}` | Release stabilisation and RC testing | `main` + `develop` |
| hotfix | `hotfix/{ticket}-{description}` | Critical production defect fixes | `main` + `develop` |

Examples: `feature/PROJ-123-bulk-order-import`, `bugfix/PROJ-456-null-ref-checkout`,
`release/2.1.0`, `hotfix/PROJ-789-payment-500`.

When asked to create a branch, always derive the branch name from this pattern — ask for (or
infer from context) the ticket ID and a short kebab-case description rather than defaulting to
an unprefixed branch name.

## 6.2 Commit message convention — Conventional Commits

```
feat(orders):     add bulk order import REST endpoint
fix(auth):        handle expired refresh token with 401 instead of 500
refactor(domain): extract Address to a proper ValueObject
test(customers):  add integration tests for duplicate email handling
docs(readme):     update local development setup instructions
chore(deps):      bump Serilog from 3.0.1 to 4.0.0
ci(pipeline):     add coverage gate to GitHub Actions workflow
```

Format: `<type>(<scope>): <short imperative description>`, where `type` is one of `feat`,
`fix`, `refactor`, `test`, `docs`, `chore`, `ci`, `perf`, `style`, `build`, `revert`.

Never write commit messages like `fixed stuff`, `WIP`, `John's changes`, or a bare ticket
number (`PROJ-123`) with no description — these are blocked by the commit-msg hook and fail
review.

## 6.3 Branch protection rules

- `main` and `develop` are protected — no direct pushes.
- At least 1 reviewer approval required (2 for auth/payments/critical paths).
- All CI checks must pass before merge is allowed.
- Stale approvals are dismissed on new pushes.
- Required linear history — squash-merge feature branches.
- Feature/bugfix branches are deleted automatically after merge.
- Signed commits are required for `main`.

## 6.4 Pull request checklist (CMMI requirement)

| Checkpoint | Verified by |
|---|---|
| PR description references ticket ID and explains WHAT and WHY | Author self-review |
| No commented-out code, debug statements, or TODO without ticket | Reviewer |
| All CI checks pass (format, build, test, coverage, SAST) | CI pipeline |
| Test coverage not reduced | Coverage report |
| Security scan (Snyk / SonarQube) — no new HIGH/CRITICAL | CI pipeline |
| At least 1 approved review (2 for sensitive areas) | Reviewer |
| All review comments resolved or explicitly deferred with ticket | Author |

When opening or describing a PR, walk this checklist explicitly rather than assuming it's
satisfied — call out any row you can't personally verify.
