---
description: Review FastAPI architecture for service/repository layering, SOLID patterns, and API router design
argument-hint: [focus: routers|services|repositories|di|all]
allowed-tools: Read, Glob
---

You are conducting a focused architectural review of FastAPI code.

Scan:
- `**/routers/**/*.py`
- `**/services/**/*.py`
- `**/repositories/**/*.py`
- `**/schemas/**/*.py`
- `**/dependencies/**/*.py`
- `**/main.py`, `**/app.py`

Check:
- Route handlers are thin and orchestrating only.
- Business rules are in services, not directly in routers.
- Repositories isolate data access and hide infra details.
- Dependency Injection through `Depends` or explicit wiring layer.
- Shared domain types are consistent across layers.

Use this report template:

- Finding ID
- Rule section reference
- Layer violation type
- File(s)
- Minimum viable refactor
- Severity (blocker / warning)

If no violations, return a clean compliance note and list positive architecture patterns found.
