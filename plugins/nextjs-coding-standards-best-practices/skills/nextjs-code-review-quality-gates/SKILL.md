---
name: nextjs-code-review-quality-gates
description: >
  Apply this skill when preparing, reviewing or merging a Next.js pull request, or
  configuring CI/CD gates. Use it for questions on reviewer count, PR size,
  coverage thresholds (80%), CI quality gates, branch names (feature/, bugfix/,
  hotfix/, refactor/), Conventional Commits, PR descriptions, main/develop flow,
  and developer/reviewer responsibilities before, during and after review.
---

# Next.js Code Review, Quality Gates & Branching

Covers: review expectations, CI/CD gates, branching/merging, and review guidelines
— mapped to §9 (9.1–9.4) of the Next.js Open Source Coding Standards document.

---

## §9.1 Review expectations

| Requirement | Standard |
|---|---|
| Minimum reviewers | 2 |
| PR size | Recommended 50–200 lines |
| Automated build | Recommended |
| Unit tests | Recommended |

Code review is mandatory before merging into main branches.

## §9.2 CI/CD quality gates

Every build passes: build success (pipeline), test coverage (Jest `--coverage`),
static analysis (SonarQube), security scan (npm audit, Snyk), dependency check
(OWASP Dependency Check), lint (ESLint), format (Prettier), type check
(`tsc --noEmit`).

| Metric | Minimum |
|---|---|
| Unit test coverage | 80% |
| Critical vulnerabilities | 0 |
| Code smells | Below threshold |

## §9.3 Branching and merging

- Git with `main` (production-ready) and `develop` (integration).
- Branch from `develop`; names like `feature/user-authentication`, `bugfix/login-error`, `hotfix/security-patch`, `refactor/user-service-cleanup`; keep them clear and short.
- Conventional Commits, e.g. `fix: resolve login validation error`.
- No temporary files, debug code or commented-out code in commits.
- PRs have a clear description, screenshots for UI changes, linked issue IDs (e.g. `Fixes #102`).
- All automated checks pass and at least one reviewer approves before merge; address all review comments; never push directly to `main`.
- Merge approved PRs into `develop`; merge `develop` into `main` only for releases; delete merged branches.

```bash
# ❌ git commit -m "changes"      (on main)
# ✅ git checkout develop && git checkout -b feature/user-authentication
#    git commit -m "feat: add login form validation"
```

## §9.4 Effective review practices

- Keep a documented, shared "Definition of Done"; automate checks (linting, static analysis).
- **Developer — during:** split work into small PRs, consider system impact, note questions, write/update docs. **Before submitting:** self-review, ensure tests/docs are complete, test in a dev environment, check standards, flag performance/security/scalability concerns, give the PR a proper title/description/screenshots/links/config notes. **After review:** apply changes with explanations, re-run tests, seek feedback if unsure, resubmit if needed. **After approval:** merge, verify in production, monitor.
- **Reviewer — before:** understand the requirements and architecture. **During:** read related docs/specs, judge readability/maintainability/scalability, scale review depth to impact, be respectful, give clear actionable feedback, flag performance/security/scalability concerns, confirm standards and docs. **After:** verify feedback addressed, re-run tests, answer author questions.

---

### Code Review Checklist (per PR)

| Check | Status |
|---|---|
| Two reviewers assigned; PR roughly 50–200 lines (§9.1) | ☐ |
| CI gates green: build, coverage, Sonar, security, dependency, lint, format, tsc (§9.2) | ☐ |
| Coverage ≥ 80%, 0 critical vulnerabilities (§9.2) | ☐ |
| Branch named per convention and cut from `develop` (§9.3) | ☐ |
| Conventional Commit messages (§9.3) | ☐ |
| No debug/temp/commented-out code committed (§9.3) | ☐ |
| PR has description, screenshots (UI), issue link (§9.3) | ☐ |
| Review comments addressed; no direct push to `main` (§9.3) | ☐ |
| Developer self-review and docs updated (§9.4) | ☐ |
| Reviewer checked standards, docs, perf/security/scalability (§9.4) | ☐ |
