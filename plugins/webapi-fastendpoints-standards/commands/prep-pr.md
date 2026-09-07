---
description: Walk through the pre-merge checklist before opening a pull request - branch name, commit messages, secrets, approved libraries, coverage, and a PR description template.
---

# Prepare for Pull Request

Guide the person through the Pull Request requirements step by step.
Don't just dump the checklist — actually run each check against the
current repository state and report a clear pass/fail before moving to
the next step.

## Step 1 — Branch name
Run `git rev-parse --abbrev-ref HEAD` and confirm it matches
`feature/{TICKET}-{desc}`, `bugfix/{TICKET}-{desc}`, `hotfix/{TICKET}-{desc}`,
or `release/v{major}.{minor}.{patch}`. If it doesn't, flag it now —
renaming a branch is much easier before a PR is opened.

## Step 2 — Commit messages
Run `git log --oneline <base-branch>..HEAD` (ask which base branch if
unclear — usually `develop`) and check every commit subject against
`<TICKET-ID>: <type>: <description>`, type in
{feat, fix, refactor, test, chore, docs, perf}, subject ≤ 72 characters.
List any commit that doesn't comply.

## Step 3 — Secrets and credentials
Scan the diff (`git diff <base-branch>..HEAD`) for anything that looks
like a hardcoded password, API key, connection string with an embedded
credential, or private key block. This mirrors what the secrets-scanner
hook checks on individual writes, but do a final pass across the whole
diff here since the hook only ever saw one file at a time.

## Step 4 — Approved libraries
List any `.csproj` changes in the diff. For each added/changed
`PackageReference`, check it against the `approved-libraries` skill:
version at or above the documented minimum, and no project referencing
both `Swashbuckle.AspNetCore` and `FastEndpoints.Swagger`.

## Step 5 — Breaking contract changes
Check whether any file under `Contracts/Requests`, `Contracts/Responses`,
or equivalent DTOs changed shape (renamed/removed/retyped a property). If
so, confirm: has the API version been bumped, and has this been flagged
for communication to consumers? Don't let a "small" DTO tweak slide
through as if it weren't a breaking change.

## Step 6 — Tests and coverage
Confirm new business rules have unit tests, and new/changed endpoints
have integration tests covering the authenticated-success, unauthenticated,
and invalid-input cases. If a coverage report is available, check it
against the per-layer targets in `testing-conventions`; otherwise note
which changed files appear to have no corresponding test file.

## Step 7 — PR description
Once the above steps pass, draft a PR title and description following the
required format:

```
Title: <TICKET-ID>: <short summary>

## What changed
...

## Why
...

## Breaking changes
<None, or a clear description + version bump + consumer-communication plan>

## Testing
<What was tested and how>
```

## Final output
Summarize: which steps passed, which need action before opening the PR,
and the drafted PR title/description text ready to paste in.
