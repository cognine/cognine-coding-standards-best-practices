---
name: kotlin-concurrency-state
description: >
  Apply this skill when writing or reviewing Kotlin coroutines, Flow, or UI state
  holders. Use it when a user asks how to launch a coroutine, whether GlobalScope is
  OK, how to run tasks in parallel, how to use supervisorScope or awaitAll, how to
  expose state from a ViewModel, or how to update MutableStateFlow safely. Also
  trigger when reviewing code for GlobalScope, raw threads, unstructured
  concurrency, or publicly mutable state.
---

# Kotlin Concurrency, Coroutines & State Management

Covers: structured concurrency, coroutine rules, state exposure and updates —
mapped to §1.4(d)(e)(g), §9 and §14 of the Kotlin Coding Standards document.

---

## §9 Concurrency & Coroutines

- Use coroutines, not threads (§1.4d).
- Use structured concurrency; never `GlobalScope` (§1.4e, §1.4g, §9).
- Also use `supervisorScope`, `awaitAll()` and `Flow` (§9).

```kotlin
// ❌ unstructured, leaks beyond the caller
GlobalScope.launch { load() }
thread { load() }

// ✅ structured
suspend fun loadAll() = coroutineScope {
    launch { load() }
}

// ✅ parallel work with isolated failures
suspend fun fetchBoth() = supervisorScope {
    listOf(async { a() }, async { b() }).awaitAll()
}
```

---

## §14 State Management

Expose read-only state; update with `update { copy() }`.

```kotlin
// ❌ mutable state exposed
val state = MutableStateFlow(UiState())
state.value = state.value.copy(loading = true)

// ✅ private mutable, public read-only, atomic update
private val _state = MutableStateFlow(UiState())
val state = _state.asStateFlow()

fun start() = _state.update { it.copy(loading = true) }
```

---

### Concurrency & State Checklist (per PR)

| Check | Status |
|---|---|
| Coroutines used instead of threads (§1.4d) | ☐ |
| No `GlobalScope` (§1.4e, §9) | ☐ |
| Structured concurrency, e.g. `coroutineScope { launch { } }` (§1.4g, §9) | ☐ |
| `supervisorScope`, `awaitAll()`, `Flow` used where applicable (§9) | ☐ |
| Mutable state is private (`_state`), exposed via `asStateFlow()` (§14) | ☐ |
| State updated with `state.update { it.copy() }` (§14) | ☐ |
