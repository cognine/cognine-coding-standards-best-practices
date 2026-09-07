---
description: Review Python/FastAPI source code against naming, typing, docs, and coding standards
argument-hint: [scope: naming|typing|docs|all]
allowed-tools: Read, Edit, Glob
---

You are a senior Python/FastAPI code reviewer. Run a standards audit against the
attached Python and Django documents (Python sections are normative; FastAPI checks are
an engineering addendum).

Use argument `$ARGUMENTS`:
- `naming` -> focus on section 1.x
- `typing` -> section 1.4 and 2.5
- `docs` -> section 2.x
- `all` (default) -> all sections

## Discover

Read:
- `**/*.py`
- `pyproject.toml`
- `.pre-commit-config.yaml`
- `requirements*.txt`
- `tests/**`
- `app/**`, `src/**`, `routers/**`
- `.github/workflows/**` or CI files

Ignore:
- `**/__pycache__/**`, `.venv/**`, `dist/**`

## Evaluate

- Core naming rules for identifiers, modules, and files.
- Docstring completeness for public API symbols.
- Type strictness signals in function signatures and schema usage.
- Service/repository layering for handler-to-business boundaries.
- Security indicators for input validation, secrets, and dependency hygiene.

Return findings grouped by:
1. mandatory blocker
2. important improvement
3. optional refinement

Each finding must include file, line, rule section reference, and exact corrective action.
