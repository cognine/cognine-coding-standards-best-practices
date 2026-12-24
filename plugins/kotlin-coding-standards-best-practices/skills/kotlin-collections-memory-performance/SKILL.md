---
name: kotlin-collections-memory-performance
description: >
  Apply this skill when writing or reviewing Kotlin collection processing, scope
  functions, memory handling, or performance-sensitive code. Use it when a user asks
  whether to use sequences, mapNotNull, apply/let/run/also, lazy initialization,
  WeakReference for listeners, or how to reduce allocations and coroutine overhead.
  Also trigger when reviewing code for large-collection chains, eager heavy
  initialization, or leaking listeners.
---

# Kotlin Collections, Scope Functions, Memory & Performance

Covers: collection operations, scope functions, memory management, performance —
mapped to §8, §10 and §15 of the Kotlin Coding Standards document.

---

## §8 Collections & Scope Functions

- Use `mapNotNull` to transform and drop nulls in one step.
- Use sequences for large data.
- Use scope functions: `apply`, `let`, `run`, `also`.

```kotlin
// ❌ eager chain over a large list
val names = bigList.filter { it.active }.map { it.name }

// ✅ lazy sequence
val names = bigList.asSequence().filter { it.active }.map { it.name }.toList()

// ✅ transform and drop nulls together
val ids = list.mapNotNull { it.id }
```

---

## §10 Memory Management

- Use lazy initialization: `val db by lazy { initDb() }`.
- Use `WeakReference` for listeners.

```kotlin
// ❌ initialised eagerly; listener held strongly
val db = initDb()
private val listener: Listener = l

// ✅
val db by lazy { initDb() }
private val listener = WeakReference(l)
```

---

## §15 Performance Guidelines

- Use sequences for large collections.
- Avoid unnecessary allocations.
- Optimize coroutine usage.

---

### Collections, Memory & Performance Checklist (per PR)

| Check | Status |
|---|---|
| `mapNotNull` and scope functions used appropriately (§8) | ☐ |
| Sequences used for large data (§8, §15) | ☐ |
| Heavy resources use `by lazy` (§10) | ☐ |
| Listeners held via `WeakReference` (§10) | ☐ |
| No unnecessary allocations (§15) | ☐ |
| Coroutine usage optimized (§15) | ☐ |
