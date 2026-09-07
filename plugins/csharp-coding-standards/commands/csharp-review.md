---
description: Review the current C# changes against Cognine's Coding Standards (naming, formatting, architecture, testing, branching, and security) and report every violation found.
---

Review the current changes (staged/unstaged git diff, or the files the user points at) against
**Cognine's C# Coding Standards & Best Practices Guide v1.0** in full. Work through each area
below in order, consulting the matching skill for detail, and report concrete findings with
file/line references — don't just say "looks fine" without checking.

1. **Naming** (`csharp-naming-conventions`) — PascalCase/camelCase/`_camelCase` usage,
   `I`-prefixed interfaces, `Async` suffixes, no Hungarian notation, no `Manager`/`Helper`
   suffixes, test naming.
2. **Formatting** (`csharp-syntax-formatting`) — brace alignment, `var` usage, `using`
   statements, object initializers, `#region` rules, method-argument wrapping (>5 params →
   parameter object), `for`-loop spacing, ternary formatting.
3. **Folder structure** (`csharp-folder-structure`) — files in the correct
   Domain/Application/Infrastructure/API/Tests project, no illegal cross-layer dependency.
4. **Comments & docs** (`csharp-comments-documentation`) — XML docs on every public member,
   no dead commented-out code, TODOs carry a ticket ID.
5. **Architecture** (`csharp-architecture-design`) — SOLID (especially Single Responsibility
   and Dependency Inversion via constructor injection), Repository pattern, guard clauses on
   every public method, correct DI lifetimes, `IOptions<T>` for config.
6. **Approved libraries** (`csharp-approved-libraries`) — any new NuGet package checked
   against Section 4's approved list / banned alternatives.
7. **Testing** (`csharp-unit-testing`) — test naming convention, Arrange-Act-Assert, coverage
   vs. the per-layer minimums, Testcontainers for repository integration tests.
8. **Branching & commits** (`csharp-branching-strategy`) — branch name pattern, Conventional
   Commit messages, and walk the full Section 6.4 PR checklist.
9. **Security** (`csharp-security-practices`) — no hardcoded secrets, parameterised
   queries only, input validation, HTTPS/security headers, and walk the full Section 8.5
   security checklist.

Finish with:
- A short **pass/fail summary table**, one row per area above.
- A prioritized list of concrete fixes for anything that failed, ordered security/architecture
  first, then style.
- An explicit note for any checklist row you could not personally verify (e.g. "Architecture
  Board review", "Dependabot PR raised") rather than assuming it's satisfied.
