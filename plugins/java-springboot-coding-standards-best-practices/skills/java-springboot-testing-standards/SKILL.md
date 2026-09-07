---
name: java-springboot-testing-standards
description: >
  Apply this skill when working on Java/Spring Boot projects that need
  guidance on testing strategy. Use this when a user asks what to unit/
  integration/contract/performance/mutation test, whether to use
  @SpringBootTest or a slice test, how to mock dependencies with Mockito,
  how to use Testcontainers, or what coverage/naming conventions apply.
  Also trigger when reviewing test files for mocking, isolation, or
  coverage compliance.
---

# Java/Spring Boot Testing Standards

Covers: testing requirements by type and Java/Spring Boot-specific testing
best practices — mapped to §10 (Testing Standards) of the Coding Standards &
Best Practices (Java and Spring Boot) document.

---

## §10.1 Test Types

| Test Type | Framework/Tool | Requirement |
|---|---|---|
| Unit Testing | JUnit 5 + Mockito + AssertJ | Mandatory — all service and utility classes |
| Integration Testing | Spring Boot Test + Testcontainers | Mandatory — all repositories and APIs |
| API/Contract Testing | Spring MockMvc or REST Assured | Mandatory — all REST controllers |
| End-to-End Testing | Selenium/Playwright (if UI) or Karate | Recommended |
| Performance Testing | Gatling or JMeter | Recommended for critical paths |
| Mutation Testing | PIT (PITest) | Recommended to validate test quality |

## §10.2 Testing Best Practices

- Follow the Arrange-Act-Assert (AAA) pattern in all test methods.
- Use descriptive test method names:
  `should_returnOrder_when_idIsValid()`.
- Mock only external dependencies — test business logic with real objects
  where possible.
- Use `@SpringBootTest` sparingly; prefer slice tests (`@WebMvcTest`,
  `@DataJpaTest`).
- Use Testcontainers for database and messaging integration tests — avoid
  in-memory H2 for production-like tests.
- Never share mutable state between test methods — each test must be
  isolated.
- Aim for minimum 70% line coverage; critical business logic should target
  90%+.

```java
// ❌ Vague name, full Spring context for a pure unit test, shared mutable state
@SpringBootTest
class OrderTests {
    static List<Order> orders = new ArrayList<>();

    @Test
    void test1() {
        orders.add(new Order());
        assertThat(orders).hasSize(1);
    }
}

// ✅ AAA pattern, descriptive name, isolated, no unnecessary Spring context
class OrderServiceTest {
    @Test
    void should_returnOrder_when_idIsValid() {
        // Arrange
        Order expected = new Order("1");
        when(orderRepository.findById("1")).thenReturn(Optional.of(expected));

        // Act
        Optional<Order> actual = orderService.getOrder("1");

        // Assert
        assertThat(actual).contains(expected);
    }
}
```

```java
// ✅ Slice test for the web layer only
@WebMvcTest(OrderController.class)
class OrderControllerTest {
    @Autowired MockMvc mockMvc;
    @MockBean OrderService orderService;

    @Test
    void should_return404_when_orderMissing() throws Exception {
        when(orderService.getOrder("x")).thenThrow(new OrderNotFoundException("x"));
        mockMvc.perform(get("/api/v1/orders/x")).andExpect(status().isNotFound());
    }
}
```

```java
// ✅ Testcontainers for a real database in integration tests
@SpringBootTest
@Testcontainers
class OrderRepositoryIT {
    @Container
    static PostgreSQLContainer<?> postgres = new PostgreSQLContainer<>("postgres:16");

    @Test
    void should_persistOrder() { ... }
}
```

---

### Testing Checklist (per PR)

| Check | Status |
|---|---|
| New service/utility code has unit tests (JUnit 5 + Mockito + AssertJ) | ☐ |
| New repositories/APIs have integration tests (Spring Boot Test + Testcontainers) | ☐ |
| New REST controllers have API/contract tests (MockMvc/REST Assured) | ☐ |
| Test names are descriptive (`should_x_when_y` style) | ☐ |
| Tests follow Arrange-Act-Assert | ☐ |
| Only external dependencies are mocked; business logic tested with real objects | ☐ |
| `@SpringBootTest` used sparingly — slice tests preferred where sufficient | ☐ |
| Testcontainers used for DB/messaging integration tests, not in-memory H2 | ☐ |
| No shared mutable state between test methods | ☐ |
| Coverage stays at or above 70% overall, 90%+ for critical business logic | ☐ |
