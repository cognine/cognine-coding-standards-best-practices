---
name: java-springboot-security
description: >
  Apply this skill when working on Java/Spring Boot projects that need
  guidance on secure coding — credential handling, Spring Security setup,
  authentication/authorization (SSO, MFA, OAuth2, RBAC, @PreAuthorize),
  JWTs, password storage, CSRF/CORS, input validation, SQL injection
  prevention, or externalized configuration. Use this when a user asks how
  to secure an endpoint, store a credential/password, configure CORS/CSRF,
  or validate request input. Also trigger when reviewing code for hardcoded
  secrets, missing validation, or insecure Spring Security configuration.
---

# Java/Spring Boot Secure Coding Expectations

Covers: credential handling and Java/Spring Boot-specific security practices
— mapped to §5.5 (Secure Coding Expectations, including "Java & Spring Boot
Security Standards") of the Coding Standards & Best Practices (Java and
Spring Boot) document.

---

## Hard-coded Credentials

- Avoid hardcoded credentials in the project.
- Store credentials outside the codebase in secure environments.
- Use cloud-based secret management tools (KMS, Azure Key Vault, etc.) for
  managing and rotating credentials.
- Never commit passwords or API keys to version control.

## Authentication and Authorization

- Implement proper authentication (SSO, MFA, OpenID, etc.) and authorization
  (RBAC, appropriate IAM policies to limit access).
- Use signed, encrypted JSON Web Tokens (JWT) for stateless session
  management, with short expiration times.
- Use secure libraries for encryption and authentication.
- Validate all user inputs to prevent SQL injection and cross-site scripting
  (XSS).
- Protect against OWASP Top 10 vulnerabilities.
- Avoid deprecated functions — they carry security, performance, and
  compatibility risk.

## Java & Spring Boot Security Standards

- Spring Security is mandatory for all applications exposing HTTP
  endpoints.
- Support SSO, MFA, and OAuth2/OpenID Connect where applicable.
- Apply RBAC using Spring Security method-level security (`@PreAuthorize`).
- Use signed and encrypted JWTs with short expiration; rotate refresh
  tokens.
- Password storage: BCrypt via Spring Security `PasswordEncoder` — never
  store plaintext.
- Enable CSRF protection for stateful apps; disable only for stateless REST
  APIs with JWT.
- Configure CORS explicitly via `WebMvcConfigurer`; never use a wildcard
  (`*`) in production.
- Validate all incoming request data using Bean Validation
  (`jakarta.validation`) with `@Valid`/`@Validated`.
- Use parameterized queries or the JPA Criteria API — never concatenate SQL
  strings.
- Encode all user-supplied data before rendering in responses.
- Externalise secrets using Spring Cloud Config, AWS SSM, Azure Key Vault,
  or Kubernetes Secrets.
- Use `@ConfigurationProperties` beans to bind and validate config; avoid
  `@Value` scattered across code.
- Store all configuration in `application.yml`; use Spring Profiles (dev,
  test, staging, prod).
- Enforce secret detection with pre-commit hooks (e.g., `git-secrets`);
  rotate secrets regularly.

```java
// ❌ Hardcoded secret, scattered @Value, plaintext password check
@Value("${no.default}")
private String apiKey = "sk_live_abc123";

if (user.getPassword().equals(rawPassword)) { ... }

// ✅ Bound config, BCrypt password check
@ConfigurationProperties(prefix = "payment")
public record PaymentProperties(String apiKey) {}

if (passwordEncoder.matches(rawPassword, user.getPasswordHash())) { ... }
```

```java
// ❌ Wildcard CORS, SQL built by concatenation
@CrossOrigin(origins = "*")
@GetMapping("/api/v1/users")
public List<User> search(@RequestParam String name) {
    return jdbcTemplate.query("SELECT * FROM users WHERE name = '" + name + "'", ...);
}

// ✅ Explicit CORS origin, parameterized query
@GetMapping("/api/v1/users")
public List<User> search(@RequestParam String name) {
    return jdbcTemplate.query("SELECT * FROM users WHERE name = ?", rowMapper, name);
}
```

```java
// ✅ Method-level RBAC
@PreAuthorize("hasRole('ADMIN')")
@DeleteMapping("/api/v1/users/{id}")
public void deleteUser(@PathVariable String id) { ... }
```

---

### Secure Coding Checklist (per PR)

| Check | Status |
|---|---|
| No hardcoded credentials anywhere in the change | ☐ |
| Spring Security is configured for any new HTTP-exposed endpoint | ☐ |
| Sensitive operations are guarded with `@PreAuthorize`/RBAC | ☐ |
| JWTs are signed, encrypted, and carry a short expiration | ☐ |
| Passwords are hashed with BCrypt via `PasswordEncoder` — never compared/stored as plaintext | ☐ |
| CSRF is enabled for stateful (cookie-based) auth; disabled only for stateless JWT APIs | ☐ |
| CORS is configured explicitly — no wildcard origin in production | ☐ |
| All `@RequestBody` DTOs are validated with `@Valid`/`@Validated` | ☐ |
| SQL uses parameterized queries or JPA Criteria API, never string concatenation | ☐ |
| User-supplied data is encoded before being rendered in a response | ☐ |
| Secrets are externalized (Spring Cloud Config/AWS SSM/Azure Key Vault/K8s Secrets) | ☐ |
| Config uses `@ConfigurationProperties`, not scattered `@Value` | ☐ |
