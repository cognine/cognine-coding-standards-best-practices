---
name: java-springboot-linting-formatting
description: >
  Apply this skill when working on Java/Spring Boot projects that need
  guidance on linting, formatting, or code-quality tooling. Use this when a
  user asks which formatter/static-analysis/security-scanning/null-safety/
  architecture-rule tool to configure for a Java project. Also trigger when
  reviewing project tooling config (Checkstyle, SpotBugs, ArchUnit) for
  compliance.
---

# Java/Spring Boot Linting, Formatting & Tooling Standards

Covers: the mandatory tooling every Java/Spring Boot project must use —
mapped to §8 (Guidelines & Tools for Linting, Hinting, and Automated
Formatting) of the Coding Standards & Best Practices (Java and Spring Boot)
document.

---

## §8.1 Mandatory Tools

Automated code quality tools must be used in all projects.

| Category | Tool |
|---|---|
| Code Formatting | Google Java Format or Checkstyle |
| Static Analysis | SonarQube / SonarCloud |
| Security Scanning | Snyk, OWASP Dependency-Check |
| Linting | SpotBugs + FindSecBugs plugin |
| Code Style | Checkstyle with project ruleset |
| Null Safety | NullAway or SpotBugs `@NonNull` |
| Architecture Rules | ArchUnit |

```java
// ✅ ArchUnit rule enforcing the layering standard from §2.3/§5.3
@ArchTest
static final ArchRule controllers_should_not_call_repositories =
    noClasses().that().resideInAPackage("..controller..")
        .should().dependOnClassesThat().resideInAPackage("..repository..");
```

---

### Linting & Formatting Checklist (per PR)

| Check | Status |
|---|---|
| Google Java Format/Checkstyle passes | ☐ |
| SonarQube/SonarCloud static analysis run on the change | ☐ |
| Security scan (Snyk/OWASP Dependency-Check) run with no new high/critical findings | ☐ |
| SpotBugs + FindSecBugs run clean | ☐ |
| Null-safety tooling (NullAway/SpotBugs `@NonNull`) shows no new warnings | ☐ |
| ArchUnit layering rules pass (no controller→repository, no cyclic package deps) | ☐ |
