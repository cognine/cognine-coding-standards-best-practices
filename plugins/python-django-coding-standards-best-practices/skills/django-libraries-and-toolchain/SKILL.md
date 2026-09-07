---
name: django-libraries-and-toolchain
description: >
  Apply this skill when deciding on Python/Django dependencies and project toolchain.
  Covers approved libraries, migration-safe lint configuration, and pre-commit setup.
---

# Django Libraries and Toolchain

## 4. Approved Libraries

- Prefer explicit, security-conscious packages from approved categories.
- Review third-party additions against compatibility with the target Django LTS version.
- Apply a license and maintenance check before adopting new packages.

## 4.1 Core and DRF Ecosystem

- Typical approved baseline:
  - `django`, `djangorestframework`, `django-environ`,
    `django-cors-headers`, `django-extensions`.
- Keep package versions pinned in one requirements source (`requirements/*.txt` or lock file).

## 5. Linting, Type Checking, and Formatting

- Use:
  - `Ruff` for linting/import checks
  - `Black` for formatting (line length 88)
  - `mypy` + `django-stubs` in strict mode
  - `bandit` for security checks
- Enable Django-relevant Ruff rules (`DJ` rule family when available).

## 5.4 Pre-commit

- Enforce tools in pre-commit to avoid drift:
  - ruff lint and ruff-format
  - black
  - mypy

## 4.4 Library Approval Process

- Request process: purpose, alternative options, maintenance status, license, CVE history.
- Require license review for non-standard packages.
- Avoid unpinned transitive dependencies.
