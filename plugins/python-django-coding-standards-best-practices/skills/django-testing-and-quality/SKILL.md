---
name: django-testing-and-quality
description: >
  Apply this skill when implementing or reviewing Django tests, branching and commit
  standards, merge readiness, and quality gates. Use for release hygiene and CI readiness.
---

# Django Testing and Quality

## 6. Branching and Merging Standards

- Branch patterns:
  - `feature/TICKET-short-desc`
  - `bugfix/TICKET-short-desc`
  - `hotfix/TICKET-short-desc`
  - `refactor/TICKET-short-desc`
  - `migration/TICKET-short-desc`
- Use concise Conventional Commit style: `type(scope): description`.

### Migration-Aware Merging

- Rebase and run migrations checks before merge.
- Resolve migration conflicts via merge migration.
- Never hand-edit applied production migrations.
- Use `django-migration-linter` in CI.

## 7. Unit Testing Conventions

- Use `pytest`/`pytest-django` with deterministic tests.
- Use `@pytest.mark.django_db` where database access is required.
- Name tests by scenario and expected result.
- Use fixtures and factories for data setup (`factory-boy` preferred).
- Keep unit and integration tests separate by folder/markers.

## 7.5 Coverage Requirements

- Overall line coverage target: 80% minimum, 90% target.
- New code and critical paths often require higher targets.

## 8/9. Security and Quality Gates

- Apply static + security checks before merge:
  - linting
  - type checks
  - tests
  - coverage
  - security scan
- Document coverage and review outcomes in MR.
