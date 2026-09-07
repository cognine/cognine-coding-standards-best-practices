---
name: java-springboot-commenting-documentation
description: >
  Apply this skill when working on Java/Spring Boot projects that need
  guidance on Javadoc, inline commenting, or project documentation. Use
  this when a user asks how to comment a class/method/package, how to
  document a REST endpoint (SpringDoc/OpenAPI), what to document at the
  project level, or what documentation artifacts (README, ADRs, changelog)
  a Spring Boot project must maintain. Also trigger when reviewing code for
  missing Javadoc, missing package-info.java, or a project missing required
  documentation.
---

# Java/Spring Boot Commenting & Documentation Standards

Covers: Javadoc and inline commenting rules, project-level documentation, and
Java/Spring Boot-specific documentation standards — mapped to §4 (Commenting
and Documentation Standards) of the Coding Standards & Best Practices (Java
and Spring Boot) document.

---

## §4.1 Javadoc and Inline Commenting Standards

- All public classes and methods must have Javadoc comments.
- Each package must include a `package-info.java` file.
- Write comments to explain *why*, not *what*; avoid comments that repeat
  the code.
- Complex business logic must include comments explaining the reasoning.
- All REST endpoints must be annotated with `@Operation` and `@ApiResponse`
  for SpringDoc OpenAPI.
- Remove outdated comments, commented-out code, and debugging comments
  before merging.
- Keep comments up to date whenever related code is modified.

```java
// ❌ No Javadoc, comment repeats the code, unannotated endpoint
public class OrderService {
    // gets the order
    public Order getOrder(String id) { ... }
}

@GetMapping("/orders/{id}")
public OrderDto getOrder(@PathVariable String id) { ... }

// ✅ Javadoc explains purpose; endpoint documented for OpenAPI
/**
 * Provides order lookup and lifecycle operations.
 */
public class OrderService {
    /**
     * Retrieves an order, including its resolved discount rules.
     * @param id the order id
     * @return the order, or empty if not found
     */
    public Optional<Order> getOrder(String id) { ... }
}

@Operation(summary = "Get an order by id")
@ApiResponse(responseCode = "200", description = "Order found")
@ApiResponse(responseCode = "404", description = "Order not found")
@GetMapping("/orders/{id}")
public OrderDto getOrder(@PathVariable String id) { ... }
```

## §4.2 Project-Level Documentation

All projects must contain documentation including:

- Requirements Documents
- Architecture diagram
- API Documentation
- Database Schema / ERD Diagrams
- Deployment Strategy
- Readme Files

## §4.3 Java & Spring Boot Documentation Standards

| Item | Standard |
|---|---|
| README | Every repository must have a README covering: purpose, setup, environment variables, run instructions |
| API Documentation | SpringDoc OpenAPI auto-generates Swagger UI; annotate all endpoints with `@Operation`, `@ApiResponse` |
| Javadoc | All public classes and methods must have Javadoc; `package-info.java` for each package |
| Architecture Diagrams | C4 model diagrams (Context, Container, Component) stored in `/docs` |
| Database Schema | ERD diagrams and Flyway/Liquibase migration history maintained in `/db/migrations` |
| ADRs | Architecture Decision Records documented for significant technical choices |
| Deployment Guide | Document environment setup, environment variables, health check endpoints, rollback steps |
| Changelog | `CHANGELOG.md` maintained using the Keep a Changelog format |

---

### Commenting & Documentation Checklist (per PR)

| Check | Status |
|---|---|
| Public classes/methods have Javadoc | ☐ |
| Each package has a `package-info.java` | ☐ |
| Comments explain *why*, not just restate the code | ☐ |
| Complex business logic has explanatory comments | ☐ |
| REST endpoints are annotated with `@Operation`/`@ApiResponse` | ☐ |
| No outdated comments, commented-out code, or debug logs left in | ☐ |
| README documents purpose, setup, env vars, run instructions | ☐ |
| A significant technical decision in this change has an ADR | ☐ |
| `CHANGELOG.md` updated (Keep a Changelog format) | ☐ |
