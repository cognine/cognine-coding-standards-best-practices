---
name: java-springboot-code-review-quality-gates
description: >
  Apply this skill when working on Java/Spring Boot projects that need
  guidance on code review process or CI/CD quality gates. Use this when a
  user asks how big a PR should be, how many reviewers are needed, what
  branch strategy to follow, what a CI/CD pipeline must check before merge,
  what test coverage or vulnerability thresholds apply, or how to conduct/
  prepare for a code review as author or reviewer. Also trigger when
  reviewing a PR description/process for compliance with these
  expectations.
---

# Java/Spring Boot Code Review & Quality Gates

Covers: code review expectations, CI/CD quality gates, coverage/vulnerability
thresholds, and the developer/reviewer review workflow — mapped to §9 (Code
Review and Quality Gates) of the Coding Standards & Best Practices (Java and
Spring Boot) document.

---

## §9.1 Code Review Expectations

Code reviews are mandatory before merging code into main branches.

| Requirement | Standard |
|---|---|
| Minimum Reviewers | 2 approved reviewers before merge to main/release branch |
| Pull Request Size | Recommended 50–200 lines of change per PR |
| PR Description | Must include: summary, screenshots (if UI), linked tickets, config changes |
| Branch Strategy | Feature branches off `develop`; PRs target `develop`; release branches for deployments |
| Automated Checks | All CI checks (build, tests, linting, Sonar, security scan) must pass before review |
| Self-Review | Author must self-review and annotate non-obvious changes before requesting review |

## §9.2 CI/CD Quality Gates

Every build must pass these automated checks:

| Quality Gate | Tool |
|---|---|
| Build Success | Maven/Gradle + Jenkins/GitHub Actions |
| Unit Tests | JUnit 5 via Surefire plugin |
| Test Coverage | JaCoCo + SonarQube |
| Static Analysis | SonarQube Quality Gate |
| Security Scan | Snyk / OWASP Dependency-Check |
| Code Style | Checkstyle / Google Java Format |
| Dependency Audit | OWASP Dependency-Check |

**Recommended Thresholds:**

| Metric | Minimum Requirement |
|---|---|
| Overall Line Coverage | Minimum 70% (via JaCoCo) |
| Critical Business Logic | Target 90%+ |
| Critical Vulnerabilities | 0 allowed in production builds |
| Code Smells (SonarQube) | Below project-defined threshold |
| Duplicated Lines | Below 3% of total codebase |

## §9.3 Guidelines for Effective Code Review and Quality

- Ensure "Definition of Done" is documented and clear to everyone.
- Use automation to speed up reviews (linting, static analysis, etc.).

**Developer — during development:**
- Break down complex tasks into smaller, easily manageable PRs.
- Consider the impact of the change on other parts of the system.
- Note questions/concerns to discuss during review.
- Write documentation for the feature/change as required; update anything
  the change makes obsolete.

**Developer — post development:**
- Review your own code before submitting for review.
- Ensure the change is complete and ready for review, including tests and
  docs.
- Verify the change has been tested in a development environment.
- Double-check adherence to the project's coding standards and best
  practices.
- Note potential performance, security, or scalability concerns for
  discussion.
- Add a proper title, description, screenshots, relevant links, and
  configuration changes to the PR.
- Approach review with an open mind, willing to learn and collaborate.

**Developer — after review:**
- Implement suggested changes, explaining where needed.
- Run tests and confirm they pass after making changes.
- Seek feedback from other team members if unsure.
- Submit for a second review if needed.

**Developer — after approval:**
- Merge the approved change into the main/feature branch.
- Verify the change functions as expected in production.
- Monitor performance/functionality and address any issues that arise.

**Reviewer — before review:**
- Understand the requirements and context of the change.
- Understand the codebase and its architecture.

**Reviewer — during review:**
- Review related documentation/design specifications.
- Consider overall code quality: readability, maintainability,
  scalability.
- Determine the appropriate depth of review based on scope and impact.
- Be respectful and professional — no personal attacks or derogatory
  comments.
- Give clear, actionable feedback with specific suggestions.
- Identify performance/security/scalability concerns and discuss them.
- Confirm the change adheres to the project's coding standards.
- Confirm relevant documentation has been updated.

**Reviewer — after review:**
- Verify all feedback has been addressed.
- Re-run tests and confirm they pass.
- Address any remaining questions/concerns from the author.

---

### Code Review & Quality Gates Checklist (per PR)

| Check | Status |
|---|---|
| PR has at least 2 approved reviewers | ☐ |
| PR size is roughly 50-200 lines (or justified if larger) | ☐ |
| PR description includes summary, screenshots, linked tickets, config changes | ☐ |
| Feature branch is off `develop`; PR targets `develop` | ☐ |
| All CI checks (build, tests, lint, Sonar, security scan) pass before review | ☐ |
| Author self-reviewed and annotated non-obvious changes | ☐ |
| Overall line coverage ≥ 70%; critical business logic ≥ 90% | ☐ |
| Zero critical vulnerabilities from the security scan | ☐ |
| Duplicated lines below 3% of the codebase | ☐ |
| All reviewer feedback addressed before merge | ☐ |
