---
description: Guided, safety-checked workflow for migrating a project from traditional Web API controllers to FastEndpoints (or vice versa) - the one scenario the standards explicitly call out as needing an isolated branch and full test coverage before merging.
argument-hint: [optional: name of the controller/feature area to migrate first]
---

# Migrate Between Controllers and FastEndpoints

The standards are explicit that mixing the two API styles in one project
is not allowed, and that migrating between them must happen "in a
separate branch with full test coverage before merging." This command
walks through that migration safely, one feature area at a time, rather
than converting everything at once.

## Step 0 — Confirm scope and direction

Ask (if not already clear from context or `$ARGUMENTS`):
- Which direction: Controllers → FastEndpoints, or FastEndpoints →
  Controllers?
- Migrate the whole project at once, or one feature area at a time
  (recommended: one at a time, starting with `$ARGUMENTS` if given)?

## Step 1 — Verify branch isolation

Run `git rev-parse --abbrev-ref HEAD`. This work must happen on a
dedicated branch — per `git-workflow`, that's `feature/{TICKET}-migrate-
<area>-to-fastendpoints` (or the controllers equivalent), not on `main`,
`develop`, or a branch already carrying unrelated changes. If the current
branch doesn't fit, stop and create the correct branch before writing any
code (the `git_workflow_guard` hook will also block a badly-named branch
or a direct commit to a protected branch, but don't rely on the hook —
get this right up front).

## Step 2 — Baseline test coverage

Before changing anything, confirm the feature area being migrated already
has test coverage (unit tests for its service methods, integration tests
for its current endpoints). If it doesn't, write those tests first,
against the *existing* implementation — they're what will prove the
migration didn't change behavior.

## Step 3 — Migrate one feature area

For each controller action (or FastEndpoints endpoint) in the feature
area:
1. Create the equivalent class in the target style, following
   `fastendpoints-repr` or `web-api-controllers` as appropriate for the
   target.
2. Carry over documentation per `documentation-standards` (XML comments →
   `Description()`, or vice versa) — don't drop response-code coverage
   in the conversion.
3. Carry over validation per `validation-strategy` — a FluentValidation
   validator moves over largely unchanged; confirm it's still
   auto-discovered (FastEndpoints) or still registered (traditional).
4. Carry over authorization roles/policies exactly — a migration is not
   the place to also change who can call an endpoint.
5. Remove the old class only after the new one passes the same test
   suite from Step 2.

## Step 4 — Confirm no mixing remains

Once the feature area is fully migrated, check that the project doesn't
now contain both an old-style and new-style implementation of the *same*
operation. The `mixed_approach_guard` hook will flag (non-blocking) new
files that look like they're introducing the other style into a
project — treat that warning seriously during a migration, since it's
exactly the situation meant to only be temporary and branch-isolated.

## Step 5 — Re-run tests and update Swagger config

Confirm the carried-over tests still pass unchanged (proving behavioral
equivalence), then update the OpenAPI setup per `openapi-swagger` —
remember the two Swagger generators (Swashbuckle vs FastEndpoints.Swagger)
must not both be referenced once the migration is complete.

## Step 6 — Prepare the PR

Once every feature area in scope is migrated and tests are green, use
`/prep-pr` to run the standard pre-merge checklist, calling out in the PR
description that this is a style migration and confirming it does not
change any request/response contract shape (or, if it does, that this
has been flagged as a breaking change per `git-workflow`).

## Output

At each step, report a clear pass/fail before moving to the next one.
Don't proceed to Step 3 without a good branch and baseline coverage; don't
proceed to Step 6 without every migrated area passing its carried-over
tests.
