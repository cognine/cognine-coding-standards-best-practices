---
name: django-naming-and-structure
description: >
  Apply this skill whenever working on Django projects that require naming, folder
  organization, and file-layout guidance. Use this for project/app naming, model/field
  naming, URL and serializer naming, and Python file placement by layer.
---

# Django Naming and File Structure

## 1. Naming Conventions, Folder & File Structure

### 1.1 Project and App Naming

- Keep the project configuration under `config/` (including `config/settings/` variants).
- App names must be short, singular-domain, lowercase snake_case nouns (for example:
  `orders`, `users`, `billing`).
- App labels should be short and unique; avoid long compound names.
- Prefer `config/settings/base.py`, `config/settings/dev.py`, `config/settings/test.py`,
  `config/settings/prod.py`.

### 1.2 Model, Field, and Manager Naming

- Model class names must be singular PascalCase (`Order`, `UserProfile`).
- Field names must be descriptive snake_case (`created_at`, `total_amount`).
- Boolean fields should use `is_`, `has_`, or `can_` prefixes.
- Foreign keys should include an explicit `related_name` and avoid ambiguous names.
- Custom managers should end with `Manager` and represent the aggregate behavior.
- Choice enums should use Django `TextChoices` / `IntegerChoices`.

### 1.3 View, URL, and Serializer Naming

- Class-based views: `ModelActionView`.
- DRF views: `ModelViewSet` or `ModelActionAPIView`.
- Serializer names should be role-specific: `Create`, `Update`, `List`, `Detail`
  (`OrderCreateSerializer`, `UserListSerializer`).
- URL names should be namespaced and action-based: `app_name:action` and RESTful path
  conventions (`/api/v1/orders/`).
- Permission classes should be explicit and intent-driven (`CanEditOrderPermission`).

### 1.4 Template and Static File Naming

- Template files should live in `templates/<app_name>/...` and be snake_case.
- Component-style partials start with `_`.
- Static files should be under `static/<app_name>/css|js|img/`.

### 1.5 Project Structure

- Recommended root shape:

  - `config/`
  - `apps/`
  - `templates/`
  - `static/`
  - `requirements/` + env-specific files
  - `manage.py`, `Dockerfile`, `docker-compose.yml`

### 1.6 App-Level File Organization

Keep module boundaries clear and mandatory:

- `models.py`, `admin.py`, `views.py`, `urls.py`, `tests/`
- `serializers.py` when using DRF
- `services.py`, `selectors.py`, `permissions.py`, `signals.py`, `tasks.py`
  only when those concerns are used.

## Recommended Enforcement

- Enforce naming consistency at code review.
- Reject ad-hoc module names that hide intent (`app_v1`, `order_management_services`).
- Move logic into the correct layer if naming implies a different file type.
