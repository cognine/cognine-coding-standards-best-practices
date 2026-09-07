---
description: Run a full audit of the current project (or a specified path) against every Web API / FastEndpoints coding standard, and produce a findings report.
argument-hint: [optional path or file glob to focus the review on]
---

# Standards Review

Perform a comprehensive review of the project (or of `$ARGUMENTS` if
given) against every standard covered by this plugin's skills. Work
through each area below, citing the specific file/line for every finding,
and rating each finding as **Blocking**, **Should Fix**, or **Nit**.

## 1. Architecture & structure
- Confirm the project consistently uses either traditional controllers or
  FastEndpoints — not a mix (unless an active, isolated migration is in
  progress).
- Check the dependency rule: Domain → nothing, Application → Domain only,
  API → Application only (Infrastructure wired only at the composition
  root).
- Confirm the folder layout roughly matches the canonical structure
  (Domain/Application/Infrastructure/API/Tests, with Contracts/Middleware/
  Filters/Extensions under the API project).

## 2. Naming
- Spot-check REST routes for noun-based, kebab-case, versioned paths with
  no more than two levels of nesting.
- Spot-check class/DTO/validator naming against the convention table.

## 3. Documentation
- Sample a handful of controller actions or FastEndpoints `Configure()`
  blocks — do documented response codes match the codes the code can
  actually return?

## 4. Controllers / FastEndpoints implementation
- For controllers: any action doing more than translating HTTP ↔ service
  calls? Any manual `ModelState` checks that could rely on the global
  filter instead?
- For FastEndpoints: any endpoint with more than one responsibility? Any
  manual `validator.Validate()` calls?

## 5. Request/response design
- Are errors returned as RFC 7807 `ProblemDetails`/`ValidationProblemDetails`
  consistently?
- Any 5xx response leaking `ex.Message` via `Detail`?

## 6. Middleware pipeline
- Read `Program.cs` and check the ordering rules (exception handling
  first; routing before authentication before authorization; endpoint
  mapping after authorization).

## 7. Validation
- For a sample of write operations, confirm structural checks live at
  Layer 1, business rules at Layer 2, and cross-entity invariants at
  Layer 3 — not everything crammed into one layer.

## 8. Caching
- Any cached read endpoint without a corresponding cache-invalidation
  call on the writes that affect it?
- Any `IDistributedCache` usage outside a service class, or without an
  explicit expiry?

## 9. OpenAPI/Swagger
- Confirm exactly one OpenAPI generator is referenced, matching the
  project's API style.

## 10. Approved libraries
- List every `PackageReference` across the solution's `.csproj` files.
  Flag any approved package below its documented minimum version, and
  flag (non-blocking) any package not on the approved list for the
  person to confirm.

## 11. Security
- Confirm authorization is secure-by-default (`FallbackPolicy` +
  `[AllowAnonymous]` opt-outs), not opt-in.
- Search for hardcoded secrets, connection strings, or keys that should
  be configuration-driven.
- Confirm rate limiting exists and auth endpoints have a stricter limit.

## 12. Observability
- Confirm `/health/live` and `/health/ready` exist and mean different
  things.
- Search for string-interpolated/concatenated logger calls, and any
  static `Log.*` usage outside `Program.cs`.

## 13. Git workflow
- Check the current branch name and recent commit messages against the
  required formats.

## 14. Testing
- Estimate whether coverage looks proportionate to the per-layer targets
  (Application 85%, Domain 90%, Infrastructure 65%, API 60%). If a
  coverage tool/report is available, run it; otherwise note which layers
  look under-tested based on the ratio of test files to source files.

## Output

Produce a single findings report grouped by the 14 areas above, each
finding tagged Blocking / Should Fix / Nit with a file reference. End with
a short summary count (e.g. "3 Blocking, 7 Should Fix, 4 Nit") and the
top 3 things to fix first.
