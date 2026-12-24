---
description: Review the current Blazor changes against Cognine's Blazor Coding Standards (hosting model, structure, naming, headers and docs, lifecycle and disposal, component design, rendering performance, forms, state, JS interop, error handling, DI, libraries, branching, bUnit tests, security) and report every violation found.
---

Review the current changes (staged + unstaged `git diff`, plus untracked files — or the files the
user points at) against **Cognine's Blazor Coding Standards** in full. First establish the
**hosting model** (`blazor-hosting-models`) because several rules depend on it. Then work through
each area, consulting the matching skill, and report concrete findings with file:line references
— never "looks fine" without checking.

1. **Hosting model** (`blazor-hosting-models`) — patterns match where each component runs (Server /
   WASM / render mode).
2. **Project structure** (`blazor-project-structure`) — files in the right folder; Blazor references
   Application only; no Infrastructure, DbContext or repositories in components.
3. **Naming** (`blazor-naming-conventions`) — PascalCase components with matching `.razor.cs` /
   `.razor.css`; `On…` callbacks; `_camelCase` fields; injected services without underscore;
   camelCase JS modules.
4. **Comments & docs** (`blazor-comments-documentation`) — file header on every component (Route on
   pages); XML summary on every `[Parameter]`/`[CascadingParameter]`; lifecycle/render decisions
   explained.
5. **Lifecycle** (`blazor-component-lifecycle`) — initial load in `OnInitializedAsync`, guarded
   reloads in `OnParametersSetAsync`, JS only after first render, every subscription/timer/JS
   reference disposed, `@implements` present.
6. **Component design** (`blazor-component-design`) — single responsibility (< ~200 lines),
   code-behind for complex components, `EventCallback` (never Action/Func-Task), `@key` on lists.
7. **Rendering performance** (`blazor-rendering-performance`) — `ShouldRender` where valuable, no
   redundant `StateHasChanged`, `InvokeAsync(StateHasChanged)` from background callbacks,
   `Virtualize` for large lists.
8. **Forms** (`blazor-forms-validation`) — `EditForm` with validators and messages, submit state,
   ViewModel→DTO mapping, safe error messages, custom inputs via `InputBase<T>`.
9. **State** (`blazor-state-management`) — simplest adequate level, Scoped AppState with
   unsubscribe, `IsFixed` cascades.
10. **JS interop** (`blazor-js-interop`) — used sparingly, modules not globals, disposal.
11. **Error handling** (`blazor-error-handling`) — `ErrorBoundary` top-level and around widgets,
    loading/empty/error states with retry, no exception text in the UI.
12. **DI** (`blazor-dependency-injection`) — correct lifetimes for the hosting model; no Singleton
    state or DbContext; DbContext factory behind services in Blazor Server.
13. **Approved libraries** (`blazor-approved-libraries`) — approved packages at/above minimums;
    Components.Authorization matches the SDK; unlisted packages flagged for review.
14. **Testing** (`blazor-unit-testing`) — bUnit tests for new/changed components (params, callbacks,
    interactions, loading/empty/error); coverage floors (90/80/60/40). Run `dotnet test` if possible.
15. **Branching & PR** (`blazor-branching-strategy`) — branch name, commit messages
    (`git log develop..HEAD --format=%s`), visual-regression screenshots for component-library
    changes, deprecation notes for parameter changes, the full PR checklist.
16. **Security** (`blazor-security-practices`) — server-side authorization behind every UI check,
    circuit/hub configuration, sensitive data handling, server-side validation, CSP, no secrets
    (including WASM `wwwroot` config).

Finish with:
- A **pass/fail summary table**, one row per area.
- A prioritised fix list — security, memory leaks and data-access layering first, then
  correctness, testing, then style.
- An explicit list of items you could **not** verify (e.g. "2 approvals", "coverage vs baseline in
  CI", "visual regression screenshots") rather than assuming they pass.
