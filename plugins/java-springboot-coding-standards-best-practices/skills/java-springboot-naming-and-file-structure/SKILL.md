---
name: java-springboot-naming-and-file-structure
description: >
  Apply this skill when working on Java/Spring Boot projects that need
  guidance on naming conventions (classes, methods, variables, constants,
  packages) or project folder/file structure. Use this when a user asks how
  to name a class/method/variable/constant/package, what suffix a
  controller/service/repository/DTO/mapper/config/exception/utility/test
  class should use, where a file should live, or how to structure a new
  Spring Boot project. Also trigger when reviewing code for naming-
  convention violations, layer separation issues, or file placement that
  doesn't match its role.
---

# Java/Spring Boot Naming Conventions & Folder/File Structure

Covers: class/method/variable/constant/package naming rules, the recommended
package structure, project-structure guidelines (layering), and file naming
by type — mapped to §2 (Naming Conventions, Folder and File Structure) and §3
(File Naming Conventions) of the Coding Standards & Best Practices (Java and
Spring Boot) document.

---

## §2.1 Naming Conventions

| Element | Convention | Example |
|---|---|---|
| Classes & Interfaces | PascalCase | `OrderService`, `PaymentRepository` |
| Methods & Variables | camelCase | `getUserById()`, `totalAmount` |
| Constants | UPPER_SNAKE_CASE | `MAX_RETRY_COUNT`, `DEFAULT_TIMEOUT` |
| Packages | lowercase, dot-separated | `com.company.project.service` |
| Enums | PascalCase (values UPPER_CASE) | `OrderStatus.PENDING` |
| Generic Type Parameters | Single uppercase letter | `T`, `E`, `K`, `V` |
| Test Classes | Suffix with `Test` | `OrderServiceTest` |

```java
// ❌ Inconsistent naming
class orderService { }
static final int max_retry_count = 3;
void GetOrder() { }

// ✅ Following §2.1
class OrderService { }
static final int MAX_RETRY_COUNT = 3;
void getOrder() { }
```

## §2.2 Project Structure with Inline Comments

```
src/main/java/com/company/project/
├── controller/        // @RestController – REST controllers
├── service/           // @Service – Business logic
├── repository/        // @Repository – Data access
├── model/             // Domain entities and DTOs
├── config/            // @Configuration – Spring configuration classes
├── exception/         // Custom exceptions and @RestControllerAdvice global handler
├── dto/               // Request/response data transfer objects
├── mapper/            // Entity-DTO mappers – MapStruct preferred
└── util/              // Stateless utility classes
```

## §2.3 Project Structure Guidelines

- Avoid circular dependencies.
- Ensure modules have single responsibility.
- Keep business logic separate from infrastructure.
- Controllers must handle HTTP requests/responses only; never contain
  business logic.
- Services must contain all business logic and orchestrate repository
  calls.
- Repositories must handle data access only; no business logic.
- DTOs must be used to transfer data between layers; validate input with
  Bean Validation.
- Centralise error handling using `@RestControllerAdvice`.

```java
// ❌ Controller doing data access and business logic
@RestController
public class OrderController {
    @GetMapping("/orders/{id}")
    public Order getOrder(@PathVariable String id) {
        Order order = orderRepository.findById(id).orElseThrow();
        if (order.getTotal() > 1000) { order.applyDiscount(); }
        return order;
    }
}

// ✅ Controller delegates; service holds the business rule
@RestController
public class OrderController {
    private final OrderService orderService;
    @GetMapping("/orders/{id}")
    public OrderDto getOrder(@PathVariable String id) {
        return orderService.getOrder(id);
    }
}
```

## §3.1 General File Naming Rules

- Java source files must match the public class name exactly (e.g.,
  `OrderService.java`).
- Use PascalCase for all Java class file names.
- Package names must be lowercase, dot-separated (e.g.,
  `com.company.project.service`).
- Keep naming consistent across the entire codebase.

## §3.2 File Naming by Type

| Type | Convention | Example |
|---|---|---|
| Controllers | PascalCase + `Controller` | `OrderController.java` |
| Services | PascalCase + `Service` | `OrderService.java` |
| Repositories | PascalCase + `Repository` | `OrderRepository.java` |
| Entities/Models | PascalCase | `Order.java`, `UserProfile.java` |
| DTOs | PascalCase + `Dto`/`Request`/`Response` | `OrderDto.java`, `CreateOrderRequest.java` |
| Mappers | PascalCase + `Mapper` | `OrderMapper.java` |
| Configuration | PascalCase + `Config` | `SecurityConfig.java` |
| Exception classes | PascalCase + `Exception` | `OrderNotFoundException.java` |
| Utility classes | PascalCase + `Utils`/`Util` | `DateUtils.java` |
| Enums | PascalCase | `OrderStatus.java` |
| Test classes | PascalCase + `Test` | `OrderServiceTest.java` |
| Integration tests | PascalCase + `IT` | `OrderControllerIT.java` |

---

### Naming & Structure Checklist (per PR)

| Check | Status |
|---|---|
| File name matches the public class name exactly | ☐ |
| Classes/interfaces use PascalCase; methods/variables use camelCase | ☐ |
| Constants use UPPER_SNAKE_CASE; packages are lowercase, dot-separated | ☐ |
| Each file's suffix matches its type (`Controller`, `Service`, `Repository`, etc.) | ☐ |
| New files land in the recommended package for their role | ☐ |
| Controllers contain no business logic or direct data access | ☐ |
| Services orchestrate repository calls; repositories contain no business logic | ☐ |
| DTOs are used between layers and validated with Bean Validation | ☐ |
| Error handling is centralized via `@RestControllerAdvice` | ☐ |
| No circular dependencies | ☐ |
