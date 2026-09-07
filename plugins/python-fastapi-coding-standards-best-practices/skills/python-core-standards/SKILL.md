---
name: python-core-standards
description: >
  Apply this skill when setting up Python repository structure, naming, and packaging
  layout. Use for module/package naming, src-layout, file organization, and shared naming
  conventions across all Python code.
---

# Python Core Standards

## 1. Naming Conventions, Folder & File Structure

### 1.1 Identifier Naming Rules

- Use meaningful names; avoid unclear abbreviations and type-encoded identifiers.
- Single-character names only for obvious loop counters/math.
- Use pronounceable, searchable names.

### 1.2 Module and Package Naming

- Package names: short, lowercase, snake_case.
- Test files use `test_<target>.py` pattern and remain in `tests/`.

### 1.3 Class, Function, Variable Naming

- Classes and type aliases: PascalCase.
- Functions, methods, variables: snake_case.
- Boolean names should begin with `is_`, `has_`, `should_`, `can_`.

### 1.4 Constants and Special Names

- Constants: UPPER_SNAKE_CASE.
- Avoid unnecessary custom dunder names unless implementing Python data model methods.

### 1.5 Project Folder Structure

- Prefer src-layout for reusable packages, or clear flat layout for internal apps.
- Recommended essentials:
  - `pyproject.toml`
  - `README.md`
  - `.env.example`
  - `src/app/...` for production code
  - `tests/...` for verification
  - `docs/`, `scripts/`, `.github/` where applicable

### 1.6 File Naming and Organization

- Use `snake_case.py`.
- Keep file length manageable; split large modules around 500 lines by responsibility.
- Order modules: imports, constants, API, internal helpers.
