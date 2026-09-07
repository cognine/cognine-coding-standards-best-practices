---
name: java-springboot-rest-api-design
description: >
  Apply this skill when working on Java/Spring Boot projects that need
  guidance on REST API design — HTTP method choice, URI naming, API
  versioning, response status codes, response envelope shape, pagination,
  or error response format. Use this when a user asks how to design a new
  endpoint, what status code to return, how to version an API, how to
  paginate a list endpoint, or how to shape an error response. Also trigger
  when reviewing controller code for REST design consistency.
---

# Java/Spring Boot REST API Design Standards

Covers: HTTP method semantics, URI naming, versioning, response codes,
response envelope, pagination, and error responses — mapped to §5.4 (REST API
Design Standards) of the Coding Standards & Best Practices (Java and Spring
Boot) document.

---

## §5.4 REST API Design Standards

| Item | Standard |
|---|---|
| HTTP Methods | GET (read), POST (create), PUT (full update), PATCH (partial update), DELETE (remove) |
| URI Naming | Lowercase, hyphen-separated nouns: `/api/v1/order-items` |
| Versioning | Prefix all endpoints with `/api/v{n}/` — e.g., `/api/v1/orders` |
| Response Codes | 200 OK, 201 Created, 204 No Content, 400 Bad Request, 401, 403, 404, 409, 500 |
| Response Envelope | Wrap all responses in a standard envelope: `{ data, status, message, timestamp }` |
| Pagination | Use Spring Data `Pageable`; return `Page<T>` with page, size, totalElements |
| Error Responses | Return RFC 7807 Problem Detail or a consistent error DTO from `@RestControllerAdvice` |
| Content Type | Produce and consume `application/json` unless otherwise required |

```java
// ❌ Verb in URI, no versioning, raw entity returned, no envelope
@GetMapping("/getOrderItems")
public List<Order> getOrderItems() { ... }

// ✅ Noun-based, versioned, paginated, enveloped response
@GetMapping("/api/v1/order-items")
public ApiResponse<Page<OrderItemDto>> getOrderItems(Pageable pageable) {
    return ApiResponse.of(orderService.getOrderItems(pageable));
}
```

```java
// ✅ Consistent create response — 201 Created with the resource
@PostMapping("/api/v1/orders")
public ResponseEntity<ApiResponse<OrderDto>> createOrder(@Valid @RequestBody CreateOrderRequest req) {
    OrderDto created = orderService.createOrder(req);
    return ResponseEntity.status(HttpStatus.CREATED).body(ApiResponse.of(created));
}
```

```java
// ✅ RFC 7807-style error response from a centralized handler
@RestControllerAdvice
public class GlobalExceptionHandler {
    @ExceptionHandler(OrderNotFoundException.class)
    public ProblemDetail handleNotFound(OrderNotFoundException ex) {
        return ProblemDetail.forStatusAndDetail(HttpStatus.NOT_FOUND, ex.getMessage());
    }
}
```

---

### REST API Design Checklist (per endpoint)

| Check | Status |
|---|---|
| HTTP method matches the operation semantics (GET/POST/PUT/PATCH/DELETE) | ☐ |
| URI is lowercase, hyphen-separated nouns — no verbs | ☐ |
| Endpoint is versioned under `/api/v{n}/` | ☐ |
| Response status code matches the outcome (200/201/204/4xx/5xx) | ☐ |
| Response body follows the standard envelope shape | ☐ |
| List endpoints use `Pageable`/`Page<T>` for pagination | ☐ |
| Error responses use RFC 7807 Problem Detail or the standard error DTO, from `@RestControllerAdvice` | ☐ |
| Endpoint produces/consumes `application/json` (or another format is explicitly justified) | ☐ |
