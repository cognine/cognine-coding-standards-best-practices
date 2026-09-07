---
name: python-docstrings-and-typing
description: >
  Apply this skill for API-facing and reusable Python code that requires documentation,
  typed interfaces, and maintainable code readability.
---

# Python Docstrings and Typing

## 2. Commenting and Documentation Standards

### 2.1 Docstring Standards (Google Style)

- Public modules, classes, functions, and methods should have docstrings.
- Use Google-style sections (`Args`, `Returns`, `Raises`) for readability.
- Private functions should be documented if behavior is non-trivial.

### 2.2 Module-Level Documentation

- Each module should describe purpose, dependencies, and exported API.

### 2.3 Inline Comments

- Keep inline comments close to complex logic only.
- Replace unclear code with clear naming before comments.

### 2.4 TODO / FIXME

- Use structured tags with ownership when temporary debt is introduced.
- Track temporary bypasses with ticket IDs and expiry intent.

### 2.5 Type Hints as Documentation

- Treat type hints as part of API documentation.
- Keep signatures explicit and strict where practical (`|`, `list[Type]`, `dict[str, ...]`).
- Avoid silent `Any` leaks in public APIs.
