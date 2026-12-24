---
name: kotlin-dependency-governance
description: >
  Apply this skill when adding, choosing, or reviewing Kotlin/Android dependencies
  or handling secrets. Use it when a user asks which library to use for DI,
  networking, async or UI, whether a library is approved, which libraries to avoid,
  or where to keep API keys. Also trigger when reviewing build files for
  unapproved or risky dependencies, or code for hardcoded secrets.
---

# Kotlin Dependency Governance & Security

Covers: approved libraries, libraries to avoid, security practices — mapped to the
"Commonly Used & Approved Libraries/Dependencies" section, §11 and §13 of the
Kotlin Coding Standards document.

---

## Approved Libraries

| Category | Library | Purpose |
|---|---|---|
| DI | Hilt / Koin | Dependency Injection |
| Networking | Retrofit / Ktor | API calls |
| Async | Coroutines | Concurrency |
| UI | Jetpack Compose | UI |

The document leaves the JSON and Testing rows without a named library; do not
invent one — confirm the choice with the project team.

Libraries must come from trusted repositories, be actively maintained, and pass
vulnerability scans.

---

## §11 Libraries to Avoid

- Deprecated Android APIs
- Heavy reflection-based libraries
- Blocking IO libraries

---

## §13 Security Practices

- Do not store secrets in code.
- Keep them in `local.properties` or secure storage.
- No hardcoded API keys.

```kotlin
// ❌
const val API_KEY = "sk_live_9f8a7b6c5d4e"

// ✅ injected from local.properties via build config
val apiKey = BuildConfig.API_KEY
```

---

### Dependency & Security Checklist (per PR)

| Check | Status |
|---|---|
| Only approved libraries used (Approved Libraries) | ☐ |
| Libraries trusted, maintained, vulnerability-scanned (Approved Libraries note) | ☐ |
| No deprecated Android APIs (§11) | ☐ |
| No heavy reflection-based libraries (§11) | ☐ |
| No blocking IO libraries (§11) | ☐ |
| No secrets in code; `local.properties` / secure storage used (§13) | ☐ |
| No hardcoded API keys (§13) | ☐ |
