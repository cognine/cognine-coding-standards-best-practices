---
name: git-workflow
description: Use when creating a branch, writing a commit message, pushing changes, or preparing a pull request for a Web API or FastEndpoints project. A companion hook mechanically blocks bad branch names, malformed commit messages, and direct commits/pushes to main or develop; this skill covers the full workflow including PR requirements the hook can't check. See also the /prep-pr command.
---

# Branching, Commits, and Pull Requests

## GitFlow branches

| Branch | Naming pattern | Purpose |
|---|---|---|
| main | `main` | Production-ready. Protected — no direct push. |
| develop | `develop` | Integration branch, always deployable to QA. |
| Feature | `feature/{TICKET}-{short-desc}` | New endpoint or feature; include tests in the same branch. |
| Bug fix | `bugfix/{TICKET}-{short-desc}` | Must not break an existing response shape without a version bump. |
| Hotfix | `hotfix/{TICKET}-{short-desc}` | Critical production patch; merges to **both** main and develop. |
| Release | `release/v{major}.{minor}.{patch}` | Release prep; tagged after QA sign-off. |

A companion hook blocks branch names that don't match one of these
patterns, and blocks any `git commit` or `git push` executed directly
against `main`/`develop` — those must go through a Pull Request.

**API-specific rule:** any change to a request or response contract shape
is a breaking change. It requires a version bump (see
`web-api-controllers`) and must be communicated to known API consumers
before deployment — don't treat a contract change as "just a bug fix"
because it fixes a bug.

## Commit message format

```
<TICKET-ID>: <type>: <short description>

<optional body explaining why, when the reason isn't obvious>
```

| Type | When |
|---|---|
| `feat:` | New feature or functionality |
| `fix:` | Bug fix |
| `refactor:` | Restructuring, no behaviour change |
| `test:` | Adding/updating tests |
| `chore:` | Dependencies, config, build |
| `docs:` | Documentation only |
| `perf:` | Performance improvement |

```
JIRA-1234: feat: add paginated employee list with department filter

BUG-892: fix: prevent null reference when leave request has no approver
The approver field was optional in the UI but the component assumed it
was always populated. Added a null check before accessing approver details.
```

Rules: always include the ticket number, keep the subject line under 72
characters, use present tense ("add feature" not "added feature"), and
add a body paragraph whenever the reason for the change isn't obvious
from the subject alone. A companion hook blocks commits whose subject
doesn't match `<TICKET-ID>: <type>: <description>` or exceeds 72
characters — if a commit is rejected, fix the message rather than
stripping the ticket reference to get it through.

## Pull Request requirements

Every PR must satisfy all of the following before merge:

- Title references the ticket number and clearly summarises the change.
- Description covers what changed, why, and any breaking changes.
- Screenshots/recordings attached for any UI or visual changes.
- At least 2 peer reviews approved, at least 1 from a Senior Developer.
- CI pipeline fully green: build + all tests + code analysis.
- No new CRITICAL or HIGH severity code-analysis issues introduced.
- Code coverage does not drop below the project baseline (see
  `testing-conventions`).
- No secrets, credentials, or connection strings in any committed file.

Use the `/prep-pr` command to walk through this checklist before opening
a PR.

## Review checklist

- Does the branch name match its type's pattern, including a real ticket
  reference (not a placeholder)?
- Does every commit message carry a ticket id and a recognised type
  prefix?
- If this change alters a request/response contract, has the version
  bump and consumer-communication step actually happened, not just been
  mentioned?
