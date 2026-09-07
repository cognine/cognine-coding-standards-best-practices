---
name: fastapi-architecture-and-patterns
description: >
  Apply this skill for FastAPI architecture reviews. Covers SOLID, DI, service/repository
  patterns, router structure, and testable application layering.
---

# FastAPI Architecture and Design

## 3. Architecture & Design Principles

### 3.1 SOLID Principles

- Keep domain services single-purpose.
- Open extension points via composition and strategy.
- Avoid rigid inheritance when protocol-based abstraction is cleaner.

### 3.2 Dependency Injection

- Use constructor injection and dependency providers where practical.
- In FastAPI, inject dependencies through `Depends`.
- Do not instantiate concrete external clients in pure business functions.

### 3.3 Repository Pattern

- Persistency access should be isolated in repository interfaces.
- Services should depend on repository abstractions, not raw sessions in every handler.

### 3.4 Service Layer Pattern

- Router handlers orchestrate request/response only.
- Business rules live in service layer (`app/services/...`).
- Validation and transformation happen at schema boundaries.

### 3.5 Design Patterns

- Use explicit adapters/wrappers for async IO and infra integration.
- Use event hooks and background tasks for side effects.

## FastAPI-specific Layering Addendum

- `routers/` should orchestrate path handlers.
- `schemas/` for request/response contracts (Pydantic).
- `services/` for use cases.
- `repositories/` for database contracts.
- `dependencies/` for reusable cross-cutting dependencies.
- `core/` for shared exceptions/settings/logging.
