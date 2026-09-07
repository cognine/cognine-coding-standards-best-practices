---
name: java-springboot-dependency-governance
description: >
  Apply this skill when working on Java/Spring Boot projects that need
  guidance on choosing, approving, or auditing Maven/Gradle dependencies.
  Use this when a user asks which library to use for a given purpose (data
  access, security, validation, mapping, logging, API docs, testing,
  migrations, caching), whether a library is safe/approved, or whether a
  package should be replaced. Also trigger when reviewing a pom.xml/
  build.gradle diff or a new dependency being added.
---

# Java/Spring Boot Dependency Governance

Covers: the approved library list and the list of libraries to avoid — mapped
to §6 (Commonly Used & Approved Libraries/Dependencies) and §7 (List of
Libraries to Avoid) of the Coding Standards & Best Practices (Java and Spring
Boot) document.

---

## §6 Approved Libraries by Purpose

| Category | Library | Purpose |
|---|---|---|
| Web Framework | Spring Boot, Spring MVC, Spring WebFlux | REST APIs and reactive services |
| Data Access | Spring Data JPA, Hibernate 6.x | ORM and repository abstraction |
| Reactive Data | Spring Data R2DBC | Non-blocking database access |
| Security | Spring Security 6.x | Authentication, authorisation, CSRF, CORS |
| Validation | Hibernate Validator (Jakarta EE) | Bean Validation on DTOs |
| Mapping | MapStruct | Compile-time entity-to-DTO mapping |
| Logging | SLF4J + Logback / Log4j2 | Structured application logging |
| API Documentation | SpringDoc OpenAPI (Swagger UI) | Auto-generated API documentation |
| Testing | JUnit 5, Mockito, AssertJ, Testcontainers | Unit, integration and contract tests |
| Build Tool | Maven 3.9+ or Gradle 8+ | Dependency management and build |
| Code Generation | Lombok | Reduce boilerplate (use judiciously) |
| DB Migration | Flyway or Liquibase | Version-controlled schema migrations |
| HTTP Client | Spring WebClient (reactive), OpenFeign | Service-to-service HTTP calls |
| Caching | Spring Cache + Redis (Lettuce driver) | Distributed cache abstraction |

Libraries/dependencies must come from trusted repositories, be actively
maintained, and have passed vulnerability scans.

## §7 Libraries to Avoid

| Category | Reason |
|---|---|
| Deprecated libraries | No longer maintained |
| Unverified GitHub packages | Security risk (poor documentation, no updates in <1.5 yrs, high number of open/stale issues) |
| Libraries with restrictive licenses | Legal risk |
| Libraries with known vulnerabilities | Security risk |
| Unmaintained ORM frameworks | Compatibility issues |
| Legacy crypto libraries | Insecure encryption |
| Deprecated Spring libraries (e.g., `spring-data-commons` <2.x) | No longer maintained; known CVEs |

```xml
<!-- ❌ Deprecated Spring Data Commons version -->
<dependency>
  <groupId>org.springframework.data</groupId>
  <artifactId>spring-data-commons</artifactId>
  <version>1.13.0.RELEASE</version>
</dependency>

<!-- ✅ Current, maintained version pulled in via Spring Boot's dependency management -->
<dependency>
  <groupId>org.springframework.boot</groupId>
  <artifactId>spring-boot-starter-data-jpa</artifactId>
</dependency>
```

---

### Dependency Governance Checklist (per PR that touches pom.xml/build.gradle)

| Check | Status |
|---|---|
| New dependency serves a purpose covered by (or genuinely missing from) the approved list | ☐ |
| Dependency comes from a trusted, actively maintained source | ☐ |
| Vulnerability scan (Snyk/OWASP Dependency-Check) run with no new high/critical findings | ☐ |
| Not on the libraries-to-avoid list (deprecated, unverified, known-vulnerable) | ☐ |
| No pre-2.x `spring-data-commons` or similarly deprecated Spring artifact introduced | ☐ |
| License is acceptable for the project | ☐ |
