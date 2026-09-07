---
description: Run a fast security and deployment-readiness audit for Python/FastAPI projects
argument-hint: [target: local|ci|release]
allowed-tools: Read, Glob
---

Perform a security-and-readiness review using standards 8.x and CI readiness sections.

Read:
- `pyproject.toml`
- `requirements*.txt` / lock files
- `app/**` and `routers/**`
- `Dockerfile`, `compose` files
- `.env.example`, `.github/workflows/**`, `.gitlab-ci.yml`

Validate:
- No hardcoded secrets in code or committed env files.
- Strict Pydantic validation at external boundaries.
- Security middleware and dependency checks present (`bandit`, `pip-audit`-like tools).
- Exception handling and safe logging practices for error paths.

Output:
- Gate status per item (`pass`, `warning`, `fail`)
- Exact fix instructions and file references
- Suggested priority order:
  1) secrets/input validation
  2) dependency/security tooling
  3) deployment hardening
  4) documentation updates
