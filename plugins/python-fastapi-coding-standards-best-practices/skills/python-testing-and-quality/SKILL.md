---
name: python-testing-and-quality
description: >
  Apply this skill when designing FastAPI test strategy, CI quality gates, branching rules,
  and commit hygiene. Use to review test structure and merge-readiness requirements.
---

# Python Testing and Quality

## 6. Branching and Merging Standards

- Branch naming should carry ticket-aware prefixes and short hyphenated descriptions.
- Conventional Commit style is preferred for changelog clarity and automation.

## 7. Unit Testing Conventions

- Use pytest as primary test stack.
- Structure tests to mirror source organization.
- Keep tests deterministic and independent.
- Use `factory` utilities for synthetic data.

### Naming

- Pattern preference: `test_<feature>_<scenario>_<expected_result>`.
- Avoid vague names like `test_ok` or `test_error`.

### Fixtures and Mocking

- Use fixtures for shared setup and cleanup.
- Mock only external boundaries (HTTP clients, DB, queue, clocks, filesystem).

## 6.6/9.1 Quality gates (adapted from docs)

- Enforce minimum test, lint, type, and security checks before merge.
- Block release-ready PRs with unresolved critical findings.
