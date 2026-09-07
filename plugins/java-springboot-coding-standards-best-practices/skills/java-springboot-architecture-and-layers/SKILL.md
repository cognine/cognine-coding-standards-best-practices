---
name: java-springboot-architecture-and-layers
description: >
  Apply this skill when working on Java/Spring Boot projects that need
  guidance on architecture and design principles (SOLID, dependency
  injection, separation of concerns), Spring's dependency injection style
  (constructor vs. field injection, circular dependencies), or the
  responsibilities of each Spring Boot layer (Controller/Service/
  Repository/Entity/DTO/Config/Exception Handler). Use this when a user
  asks how to structure a feature, which injection style to use, or what a
  given layer should/shouldn't do. Also trigger when reviewing code for
  layering violations, field injection, or misplaced business logic.
---

# Java/Spring Boot Architecture, Dependency Injection & Layer Responsibilities

Covers: the Architecture & Design Principles Matrix, Spring Boot Dependency
Injection Standards, and Spring Boot Layer Responsibilities — mapped to §5.1,
§5.2, and §5.3 of the Coding Standards & Best Practices (Java and Spring
Boot) document.

---

## §5.1 Architecture & Design Principles Matrix

| Principle | Description | Mandatory / Recommended |
|---|---|---|
| SOLID Principles | Single Responsibility, Open/Closed, Liskov, Interface Segregation, Dependency Inversion | Mandatory |
| Dependency Injection | All dependencies resolved via Spring IoC container; no manual instantiation of services | Mandatory |
| Separation of Concerns | Separate business logic, data access and presentation layers | Mandatory |
| Domain-Driven Design | Model code around business domain concepts; use aggregates and value objects | Recommended |
| Clean Architecture | Business logic must be independent of frameworks, databases and delivery mechanisms | Recommended |
| Modular Architecture | Break application into logical modules or services | Mandatory |

## §5.2 Spring Boot Dependency Injection Standards

| Item | Standard |
|---|---|
| Preferred Style | Constructor injection — makes dependencies explicit and supports immutability |
| Avoid | Field injection (`@Autowired` on fields) — hides dependencies and complicates testing |
| Avoid | `@Autowired` on setters unless optional dependencies are required |
| Lombok Integration | Use `@RequiredArgsConstructor` with `final` fields for concise constructor injection |
| Circular Dependencies | Resolve by refactoring; never use `@Lazy` as a workaround in production code |

```java
// ❌ Field injection — dependency hidden, hard to unit test without Spring context
@Service
public class OrderService {
    @Autowired
    private PaymentService paymentService;
}

// ✅ Constructor injection via Lombok — explicit, immutable, easy to test
@Service
@RequiredArgsConstructor
public class OrderService {
    private final PaymentService paymentService;
}
```

```java
// ❌ @Lazy papering over a circular dependency
@Service
public class OrderService {
    public OrderService(@Lazy PaymentService paymentService) { ... }
}

// ✅ Refactored to remove the cycle — extract the shared behavior
@Service
public class OrderService {
    public OrderService(PaymentService paymentService) { ... }
}
```

## §5.3 Spring Boot Layer Responsibilities

| Layer | Responsibility | Annotation |
|---|---|---|
| Controller | Handle HTTP requests/responses; delegate to Service; never contain business logic | `@RestController` |
| Service | Contain all business logic; orchestrate repository calls; apply transactions | `@Service` |
| Repository | Data access only; no business logic; return entities or projections | `@Repository` |
| Model / Entity | Represent database tables; annotate with JPA; no business methods | `@Entity` |
| DTO | Transfer data between layers; validate input with Bean Validation | `@Valid` / records |
| Config | Define beans, security, and infrastructure configuration | `@Configuration` |
| Exception Handler | Centralise error handling and return consistent error responses | `@RestControllerAdvice` |

```java
// ❌ Business logic and data access in the controller
@RestController
public class OrderController {
    @PostMapping("/orders")
    public Order createOrder(@RequestBody CreateOrderRequest req) {
        Order order = new Order(req.items());
        if (order.getTotal() > 1000) order.applyDiscount();
        return orderRepository.save(order);
    }
}

// ✅ Each layer does exactly its job
@RestController
@RequiredArgsConstructor
public class OrderController {
    private final OrderService orderService;

    @PostMapping("/orders")
    public OrderDto createOrder(@Valid @RequestBody CreateOrderRequest req) {
        return orderService.createOrder(req);
    }
}

@Service
@RequiredArgsConstructor
public class OrderService {
    private final OrderRepository orderRepository;

    @Transactional
    public OrderDto createOrder(CreateOrderRequest req) {
        Order order = Order.from(req);
        order.applyDiscountIfEligible();
        return OrderDto.from(orderRepository.save(order));
    }
}
```

---

### Architecture & Layers Checklist (per PR)

| Check | Status |
|---|---|
| Mandatory matrix principles (SOLID, DI, SoC, Modular Architecture) are followed | ☐ |
| Recommended matrix principles considered where they fit (DDD, Clean Architecture) | ☐ |
| Dependencies are constructor-injected, not field-injected | ☐ |
| `@Autowired` on setters used only for genuinely optional dependencies | ☐ |
| No `@Lazy` masking an unresolved circular dependency | ☐ |
| `@RequiredArgsConstructor` + `final` fields used where Lombok is adopted | ☐ |
| Controllers only handle HTTP request/response, delegate everything else | ☐ |
| Services hold business logic and orchestrate repository calls | ☐ |
| Repositories contain no business logic | ☐ |
| Entities have no business methods; DTOs validate input | ☐ |
| A `@RestControllerAdvice` centralizes error handling | ☐ |
