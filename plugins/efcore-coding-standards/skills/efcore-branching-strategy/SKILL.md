---
name: efcore-branching-strategy
description: The GitFlow branching strategy for EF Core projects (with the rule that entity changes and their migrations must be committed in the same branch), the commit message format ([Ticket]: type: description with mandatory ticket reference), and pull request requirements. Use this skill whenever creating a git branch, writing a commit message, or opening a pull request that includes EF Core / entity / migration changes. This complements automated hooks that validate branch names and commit messages before the git command runs.
---

# EF Core Branching & Merging Standards

Companion hooks (`check_branch_name.py` and `check_commit_message.py`) validate branch names
and commit messages before the underlying `git` command runs, and block non-conforming ones.

## GitFlow strategy

Standard GitFlow, with one EF-specific rule: **migrations must always be committed in the same
branch/commit as the entity change that triggered them.** Separating an entity change from its
migration into different branches causes merge conflicts in the model snapshot file
(`*ModelSnapshot.cs`) that are very difficult to resolve — never split them across branches or
defer "I'll add the migration later."

| Branch | Naming pattern | Purpose |
|---|---|---|
| main | `main` | Production-ready code. Protected — no direct push. |
| develop | `develop` | Integration branch — always deployable to QA. |
| Feature | `feature/JIRA-{id}-{short-desc}` | New feature, including entity changes and migrations in the same branch. |
| Bug Fix | `bugfix/BUG-{id}-{short-desc}` | Non-critical fix. Include the migration if the schema changes. |
| Hotfix | `hotfix/HF-{id}-{short-desc}` | Critical production patch. Merge to **both** main and develop. |

Note the ticket prefix differs by branch type — `JIRA-` for features, `BUG-` for bug fixes,
`HF-` for hotfixes — match the prefix to the branch type.

## Commit message standards

Format: `[Ticket]: type: short description of what changed` (max 72 characters on the subject
line). Allowed types: `feat | fix | refactor | test | chore | docs | perf`.

**Always include the ticket number — this is the single most important habit.** A developer
reading the git log six months later should jump straight from the commit to the work item
that drove the change.

| Prefix | When to use | Example |
|---|---|---|
| `feat:` | New feature or functionality | `JIRA-1234: feat: add employee search by department` |
| `fix:` | Bug fix | `BUG-567: fix: null reference on empty leave request` |
| `refactor:` | Code restructure, no behaviour change | `JIRA-2201: refactor: extract salary calc to SalaryCalculator` |
| `test:` | Adding or updating tests | `JIRA-3301: test: add unit tests for service layer` |
| `chore:` | Dependencies, config, build scripts | `JIRA-4102: chore: upgrade NuGet packages to latest stable` |
| `docs:` | Documentation changes only | `JIRA-5001: docs: update README with deployment steps` |
| `perf:` | Performance improvement | `JIRA-6012: perf: add AsNoTracking to list queries` |

```
BUG-892: fix: prevent null reference when leave request has no approver
The approver field was optional in the UI but the service assumed it was
always populated. Added a null check before accessing approver details.
```

Rules every commit follows:
- Ticket number always included.
- Subject line under 72 characters.
- Present tense — "add feature", not "added feature".
- Specific enough to understand the change without reading the diff.
- A body paragraph explaining WHY when the reason isn't obvious from the subject.
- Never commit directly to `main` or `develop` — always via a Pull Request.

## Pull request requirements

Every PR is a quality gate and must satisfy all of the following before merge:

- Title references the ticket number and clearly summarises the change.
- Description covers what changed, why, and any breaking changes.
- Screenshots/evidence attached for any UI or output-facing change.
- **At least 2 peer reviews approved — at least 1 must be a Senior Developer.**
- CI pipeline fully green: build + all tests + code analysis pass.
- No new CRITICAL or HIGH severity code-analysis issues introduced.
- Code coverage does not drop below the project baseline.
- No secrets, credentials, or connection strings in any committed file.

When opening or describing a PR involving EF Core changes, walk this checklist explicitly.
