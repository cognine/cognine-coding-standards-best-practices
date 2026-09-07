---
name: django-architecture-and-patterns
description: >
  Apply this skill when assessing Django architecture patterns. Use for MTV layer boundaries,
  service layer usage, selector/repository patterns, SOLID practice, and API design choices
  with Django REST Framework.
---

# Django Architecture and Design

## 3. Architecture & Design Principles

### 3.1 MTV Pattern and Layer Separation

- Preserve clear boundaries:
  - `models`: persistence and schema
  - `views`: request/response orchestration
  - `templates`: presentation
  - `services`: business orchestration
  - `selectors`: read/query composition
- Avoid business logic, API calls, and emails inside models and views.

### 3.2 Service Layer Pattern

- Place business logic in service functions/classes.
- Keep services framework-agnostic; do not pass `HttpRequest` around for core domain rules.
- Use keyword-only arguments where practical for call-site clarity.

### 3.3 Selector / Repository Pattern

- Complex querysets should live in selectors or repositories.
- Keep views and services consuming selectors, not constructing one-off ORM chains.

### 3.4 SOLID Principles in Django

- SRP: one change reason per component.
- OCP / extension: prefer composition and strategy over modifying old logic.
- ISP / DIP: prefer focused interfaces and abstraction-based dependencies.

### 3.5 API Design with DRF

- Use `ViewSet` for standard CRUD.
- Use explicit serializers for action types (`Create`, `Update`, `List`, `Detail`).
- Use pagination for list endpoints and stable ordering/filtering semantics.
- Keep error responses consistent via central exception handling.

## Implementation guidance

- Domain services should not be coupled to HTTP transport details.
- Keep write paths separate from read selectors for maintainability.
