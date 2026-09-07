---
name: fastapi-libraries-and-toolchain
description: >
  Apply this skill when selecting libraries and toolchain for FastAPI services. Includes
  approved dependency policy, lint/type tool setup, and operational tooling standards.
---

# FastAPI Libraries and Toolchain

## 4. Approved Libraries

- Prefer standard library first (`pathlib`, `dataclasses`, `typing`, `contextlib`).
- Use approved third-party libraries and require explicit review for new additions.
- Maintain approved licensing and maintenance checks.

## 5. Toolchain

- Mandatory: `ruff`, `black`, `mypy`, `bandit`, `pre-commit`.
- Ruff line length can remain project-specific; Black 88 recommended for readability.
- Use strict mypy settings in CI (or equivalent static type enforcement).

### Python versions

- Target modern interpreter as configured by project (Python 3.10+ minimum in document baseline).

## 10. Static Analysis Matrix

- Run static checks in CI: lint, format, type checks, security checks, dependency checks,
  and complexity/reporting checks where useful.
