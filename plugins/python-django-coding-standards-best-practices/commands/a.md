---
description: Review Django source code against Django coding standards and generate a prioritized remediation report
argument-hint: [scope: naming|architecture|security|all]
allowed-tools: Read, Edit, Glob
---

You are a senior Django engineering reviewer running a standards audit using the
attached Coding Standards for Django and Python.

Use argument `$ARGUMENTS` to focus scope:
- `naming` -> section 1
- `architecture` -> sections 3
- `security` -> section 8
- `all` (default) -> all sections

## Step 1 — Discover files

Use Glob for all auditable files:
1. `**/*.py`
2. `requirements*.txt`, `requirements/*.txt`
3. `pyproject.toml`
4. `.pre-commit-config.yaml`
5. `manage.py`
6. `config/settings/**/*.py`

Ignore generated artifacts and migration internals unless reviewing migration naming and
documentation standards:
- `**/__pycache__/**`
- `**/migrations/__init__.py`
- `**/.venv/**`

## Step 2 — Apply audit rubric

### Naming and structure
- Project config under `config/`
- App and model naming consistency
- URL, view, and serializer naming
- template/static layout

### Documentation and contracts
- model docstrings and field comments
- DRF view docstrings
- serializer `help_text`
- migration naming and settings sectioning

### Architecture
- strict MTV separation
- business logic in services
- selectors/repositories for complex queries
- DRF action design and pagination

### Security and deployment checks
- CSRF/XSS/SQLi risk patterns
- secret storage checks
- hardcoded credentials in source
- secret management and `.env` conventions

## Step 3 — Report format

For each issue include:
- file path
- approximate line
- section reference (for example "3.2")
- severity (mandatory / warning)
- concise fix

Return:
1. Executive summary count
2. Mandatory blockers
3. Recommended fixes
4. Quick file-by-file checklist

If you detect no issue in requested scope, explicitly state compliance for that scope.
