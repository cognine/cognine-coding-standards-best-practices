---
description: Validate Django project quality gate readiness from config, coverage, and CI posture
argument-hint: [target: local|ci|release]
allowed-tools: Read, Glob
---

Run a quality-gate review against attached standards.

Inspect:
- `pyproject.toml`
- `.pre-commit-config.yaml`
- `requirements*`
- `pip`/`pytest` configuration files
- test structure under `tests/`
- migration files under `migrations/`
- CI workflow files (`.github/workflows/**`, `.gitlab-ci.yml`, `azure-pipelines.yml`)

Checklist:
1. Lint/type/format tools defined and enabled (section 5).
2. Tests and coverage files exist and are deterministic (section 7).
3. Security scans in CI for bandit/pip-audit equivalents (section 8).
4. Branch/merge/review requirements represented in project process files.
5. Release pre-checks (`check --deploy`, migrations, static collection) documented.

Output as:
- Gate-by-gate status (`pass`, `warning`, `fail`).
- Exact files/lines to edit for each failing gate.
- Required remediation order from lowest to highest risk.
- Final readiness: `READY` / `NOT READY`.
