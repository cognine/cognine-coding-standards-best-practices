---
name: react-architecture
description: >
  Apply this skill whenever working on React.js projects that require guidance on
  architecture and design principles. Use this when a user asks about how to structure a
  React application architecturally, which design principles to follow (SOLID, Clean
  Architecture, DDD, Modular Architecture), how to enforce separation of concerns, how
  to apply dependency injection, or how to decide between mandatory vs recommended
  architectural patterns. Also trigger when reviewing code or project structure for
  architectural conformance, or when advising on how to keep business logic independent
  of framework concerns.
---

# React Architecture & Design Principles

Covers: Architecture & Design Principles overview and the Architecture Principles Matrix.

---

## 5. Architecture & Design Principles

All React projects must align with the defined architecture and design principles below.
These standards may be adjusted based on client-specific architecture requirements — in
such cases, project teams should discuss with the Practice Head and recommend the most
appropriate principles from this section.

**Core goal:** ensure that the codebase remains maintainable, extensible, testable, and
decoupled from any specific framework or infrastructure concern.

---

## 5.1 Architecture & Design Principles Matrix

| Principle | Description | Mandatory / Recommended |
|---|---|---|
| **SOLID Principles** | Ensure maintainable and extensible code; apply Single Responsibility, Open/Closed, Liskov Substitution, Interface Segregation, and Dependency Inversion across components, hooks, and services | Mandatory |
| **Dependency Injection** | Follow loose coupling between components; inject dependencies rather than importing them directly inside logic units | Mandatory |
| **Separation of Concerns** | Separate business logic, data access, and presentation layers — components render UI, hooks manage logic, services handle API/data | Mandatory |
| **Domain-Driven Design (DDD)** | Model code based on business domain concepts; organize features around domain entities and bounded contexts | Recommended |
| **Clean Architecture** | Maintain independence of business logic from the framework; the core domain should not import React, Redux, or any external library directly | Recommended |
| **Modular Architecture** | Break the application into logical modules or feature slices; each module is self-contained with its own components, hooks, services, and state | Mandatory |

### Key Architectural Guidelines

**Separation of Concerns in Practice**

```
src/features/user/
├── components/         // UI only — no API calls, no state logic
├── hooks/              // Business logic + local state
├── services/           // API calls only (userService.ts)
├── store/              // Redux slice (userSlice.ts)
└── types/              // TypeScript interfaces/types
```

**SOLID in React — Quick Reference**

| Principle | React Application |
|---|---|
| Single Responsibility | Each component does one thing; each hook manages one concern |
| Open/Closed | Extend component behaviour via props/composition, not mutation |
| Liskov Substitution | Interchangeable components must honour the same prop contracts |
| Interface Segregation | Don't pass props a component doesn't need; prefer specific interfaces |
| Dependency Inversion | Depend on abstractions (interfaces, hook contracts), not concrete services |

**Modular Architecture — Feature Slice Pattern**

Each feature module should be independently testable and deployable. Avoid cross-feature
imports except through a shared `components/` or `utils/` boundary. Use barrel files
(`index.ts`) to expose only what needs to be public.

**Clean Architecture Layer Order (outer → inner)**

```
Framework (React, Redux) →
  Interface Adapters (components, hooks, slices) →
    Application Use Cases (custom hooks, service orchestration) →
      Domain Entities (pure TypeScript — no React imports)
```

Inner layers must never depend on outer layers. Business rules live in the innermost layer.

### When Client Architecture Differs

If a client mandates a different architectural approach (e.g., hexagonal architecture,
micro-frontends, monorepo patterns), teams should:

1. Document the deviation and the justification
2. Identify which mandatory principles can still be upheld within the client model
3. Align with the Practice Head before proceeding
4. Apply the spirit of SOLID and Separation of Concerns even if the structural form differs
