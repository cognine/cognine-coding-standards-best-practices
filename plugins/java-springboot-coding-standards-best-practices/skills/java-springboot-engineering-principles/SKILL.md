---
name: java-springboot-engineering-principles
description: >
  Apply this skill when working on Java/Spring Boot projects that need
  guidance on core engineering principles, mandatory coding standards,
  Java-specific style rules (indentation, brace style, imports, exceptions,
  Optional vs null, try-with-resources, generics), or Spring Boot
  recommended practices (interfaces for services, @Transactional scope,
  Flyway/Liquibase). Use this when a user asks how a piece of Java/Spring
  Boot code should be structured or styled. Also trigger when reviewing
  code for baseline engineering quality.
---

# Java/Spring Boot Core Engineering Principles

Covers: the seven core principles the standards framework is built on,
mandatory coding standards, Java-specific style rules, and recommended
practices (including Spring Boot-specific ones) — mapped to §1.3 (Core
Engineering Principles), §1.4 (Mandatory Coding Standards, including "Java
Specific Coding Standards"), and §1.5 (Recommended Practices, including
"Spring Boot Recommended Practices") of the Coding Standards & Best Practices
(Java and Spring Boot) document.

---

## §1.3 Core Engineering Principles

| Principle | What it means |
|---|---|
| Readability | Code must be clear, self-documenting, and easy to follow by any team member |
| Maintainability | Code must support long-term evolution with minimal rework |
| Consistency | Follow Java and Spring Boot conventions uniformly across all modules |
| Security | Apply secure coding practices at every layer of the application |
| Testability | All code must be designed for automated unit and integration testing |
| Modularity | Components must be loosely coupled and independently deployable |
| Performance | Optimise for throughput, avoid blocking I/O and unnecessary object creation |

## §1.4 Mandatory Coding Standards

- Follow language-specific coding conventions.
- Avoid hardcoded configurations.
- Implement proper exception handling.
- Maintain consistent naming conventions.
- Avoid duplicated code.
- Maintain separation of concerns.
- Ensure secure handling of sensitive data.

### Java Specific Coding Standards

- Use 4-space indentation (no tabs); max line length 120 characters.
- K&R brace style: opening brace on the same line as the declaration.
- No wildcard imports; static imports only for test assertions.
- File length: aim for under 300 lines; method length: prefer under 30
  lines.
- Class member order: static fields → instance fields → constructors →
  methods → inner classes.
- Avoid hardcoded values — use constants, enums, or externalised
  configuration.
- Never swallow exceptions silently; implement proper exception handling.
- Prefer immutable objects where feasible (`final` fields, records in Java
  16+).
- Avoid `null` returns — prefer `Optional<T>` to signal absence of a value.
- Use try-with-resources for all `AutoCloseable` resources.
- Avoid raw types — always parameterise generics.
- One blank line between methods; two between top-level declarations.

```java
// ❌ Wildcard import, swallowed exception, null return, raw type
import java.util.*;

public Order findOrder(String id) {
    try {
        return repository.findById(id);
    } catch (Exception e) {
    }
    return null;
}
List orders = new ArrayList();

// ✅ Named imports, Optional, proper exception handling, parameterized generic
import java.util.Optional;

public Optional<Order> findOrder(String id) {
    try {
        return repository.findById(id);
    } catch (DataAccessException e) {
        log.error("Failed to load order {}", id, e);
        throw new OrderLookupException(id, e);
    }
}
List<Order> orders = new ArrayList<>();
```

## §1.5 Recommended Practices

- Prefer composition over inheritance.
- Write self-documenting code.
- Maintain small and focused methods.
- Keep modules loosely coupled and highly cohesive.

### Spring Boot Recommended Practices

- Keep the `@SpringBootApplication` class minimal — no business logic in the
  main class.
- Prefer interfaces for service contracts — facilitates mocking and multiple
  implementations.
- Use Spring Events for decoupled inter-module communication.
- Apply `@Transactional` at the service layer; keep transactions as short as
  possible.
- Avoid anemic domain models — encapsulate related behaviour within domain
  objects.
- Use Flyway or Liquibase for database schema migration management.

```java
// ❌ Business logic in the main class
@SpringBootApplication
public class OrderApplication {
    public static void main(String[] args) {
        SpringApplication.run(OrderApplication.class, args);
        // ... reads a file, seeds data, calls a service ...
    }
}

// ✅ Minimal main class; seeding handled by a dedicated component
@SpringBootApplication
public class OrderApplication {
    public static void main(String[] args) {
        SpringApplication.run(OrderApplication.class, args);
    }
}
```

---

### Engineering Principles Checklist (per PR)

| Check | Status |
|---|---|
| No hardcoded configuration; secure handling of sensitive data | ☐ |
| 4-space indentation, ≤120 char lines, K&R braces | ☐ |
| No wildcard imports | ☐ |
| Files under ~300 lines; methods under ~30 lines | ☐ |
| Class members ordered: static → instance → constructors → methods → inner classes | ☐ |
| Exceptions are never swallowed silently | ☐ |
| Immutable objects preferred (`final`, records) | ☐ |
| No `null` returns — `Optional<T>` used instead | ☐ |
| `try-with-resources` used for all `AutoCloseable` resources | ☐ |
| No raw types — generics always parameterised | ☐ |
| `@SpringBootApplication` class stays minimal | ☐ |
| Service contracts use interfaces; `@Transactional` scoped to the service layer | ☐ |
| Domain models encapsulate behaviour, not just data (no anemic models) | ☐ |
| Schema changes go through Flyway/Liquibase migrations | ☐ |
