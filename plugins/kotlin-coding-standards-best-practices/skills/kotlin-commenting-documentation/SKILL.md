---
name: kotlin-commenting-documentation
description: >
  Apply this skill when writing or reviewing Kotlin comments, KDoc, or project
  documentation. Use it when a user asks whether to add a comment, how to write
  KDoc for a function or class, what a Kotlin project README must contain, or when
  reviewing code for redundant comments, commented-out code, stale comments, or
  undocumented public APIs.
---

# Kotlin Commenting & Documentation

Covers: inline comments, KDoc for public APIs, project-level documentation — mapped
to §4 (4.1–4.3) of the Kotlin Coding Standards document.

---

## §4.1 Inline Commenting Standards

- Comment only when intent is not obvious.
- Explain **why** the logic exists, not **what** it does.
- Skip comments that repeat the code.
- Remove commented-out code before merging.
- Update comments whenever the code changes.

```kotlin
// ❌ restates the code; leaves dead code
// increment counter
counter++
// val old = legacyLoad()

// ✅ explains why
// Backend rejects page sizes above 100, so cap before calling.
val size = minOf(requested, MAX_PAGE_SIZE)
```

---

## §4.2 Function and Class Documentation

Document public APIs with KDoc (`/** */`). For functions cover parameters, return
values and exceptions.

```kotlin
// ❌ public API with no documentation
fun parse(raw: String): User

// ✅
/**
 * Parses a user from its JSON representation.
 *
 * @param raw JSON text of the user.
 * @return the parsed [User].
 * @throws SerializationException if [raw] is not valid.
 */
fun parse(raw: String): User
```

---

## §4.3 Project-Level Documentation

Every project must include: architecture diagrams, API contracts, setup
instructions, a README file, and dependency documentation.

---

### Documentation Checklist (per PR)

| Check | Status |
|---|---|
| Comments only where intent is non-obvious (§4.1) | ☐ |
| Comments explain why, not what (§4.1) | ☐ |
| No redundant comments (§4.1) | ☐ |
| No commented-out code (§4.1) | ☐ |
| Comments updated with code changes (§4.1) | ☐ |
| Public APIs have KDoc (§4.2) | ☐ |
| KDoc covers parameters, return values, exceptions (§4.2) | ☐ |
| Architecture diagrams, API contracts, setup, README, dependency docs exist (§4.3) | ☐ |
