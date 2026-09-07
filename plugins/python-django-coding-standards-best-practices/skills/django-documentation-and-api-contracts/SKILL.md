---
name: django-documentation-and-api-contracts
description: >
  Apply this skill when reviewing Django model, view, serializer, template, migration,
  and settings documentation quality. Use for API contract clarity, docstrings, help text,
  and inline comments for critical behavior.
---

# Django Documentation and API Contracts

## 2. Commenting and Documentation Standards

### 2.1 Model Documentation

- Every model should have a class docstring describing business intent, lifecycle,
  invariants, and constraints.
- Non-obvious fields should include inline comments where behavior is non-trivial.
- Use `TextChoices`/`IntegerChoices` with clear value labels.

### 2.2 View and Endpoint Documentation

- DRF views / ViewSets should include docstrings for endpoint intent and behavior.
- Include action-level descriptions (`list`, `create`, `retrieve`, `update`, etc.).
- Keep endpoint behavior explicit for schema and human review.

### 2.3 Serializer and Form Documentation

- Add `help_text` to public serializer fields.
- Document field-level validation in `validate_<field>()` or `validate()`.
- Prefer forms with explicit help text for UX and API usability.

### 2.4 Template Comments

- Use Django template comments for template-level intent:
  `{# ... #}`.
- Avoid placing sensitive details in HTML comments.

### 2.5 Migration and Settings Documentation

- Use descriptive migration names in `makemigrations --name ...`.
- Add migration comments for data transformation rationale.
- Group settings by concern (`Database`, `Cache`, `Auth`, etc.).

## Practical review checklist

- If a model, endpoint, serializer, or migration change is not documented,
  request clarification before merge.
- Prefer explicit, auditable names over implicit side-effect behavior.
