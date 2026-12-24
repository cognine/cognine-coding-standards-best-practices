---
name: kotlin-engineering-principles
description: >
  Apply this skill when writing or reviewing Kotlin code and the question is about
  the team's core engineering principles, mandatory vs recommended coding rules,
  language/syntax idioms, function and control-flow style, or class design. Use it
  when a user asks "should I use val or var", "when do I use data class / value
  class / sealed class", "how should I write this function", "when vs if/else",
  default parameters vs overloads, string templates, or expression functions. Also
  trigger when reviewing Kotlin code for immutability, hardcoded values, or
  class-design issues.
---

# Kotlin Engineering Principles, Syntax & Class Design

Covers: core principles, mandatory and recommended standards, language and syntax
idioms, functions and control flow, classes and architecture — mapped to §1.3, §1.4,
§1.5, §3, §6 and §7 of the Kotlin Coding Standards document.

---

## §1.3 Core Engineering Principles

| Principle | What it means when you write code |
|---|---|
| Readability | Code is clear and understandable at a glance |
| Safety | Avoid runtime crashes through null safety |
| Immutability | Prefer `val` over `var` |
| Performance | Use collections and coroutines efficiently |
| Modularity | Keep code loosely coupled and reusable |

---

## §1.4 Mandatory Standards

The seven mandatory rules, restated:

| Rule | Do | Instead of |
|---|---|---|
| (a) Immutability | `val` by default | `var` unless reassigned |
| (b) Null safety | `?.`, `?:` | `!!` |
| (c) No hardcoded values | named constants / config | literals scattered in code |
| (d) Concurrency | coroutines | raw threads |
| (e) Scope | structured scopes | `GlobalScope` |
| (f) State | `sealed class` for state | loose flags / nullable fields |
| (g) Structure | structured concurrency | fire-and-forget jobs |

```kotlin
// ❌ var that never changes, magic number
var limit = 50
fun page(items: List<Item>) = items.take(50)

// ✅ immutable, named
private const val PAGE_SIZE = 50
fun page(items: List<Item>) = items.take(PAGE_SIZE)
```

---

## §1.5 Recommended Practices

- Use `data class` for DTOs.
- Prefer expression functions.
- Use scope functions effectively.
- Use `Flow` for reactive streams.

---

## §3 Language & Syntax Best Practices

Use expression functions and string templates; avoid manual concatenation.

```kotlin
// ❌ block body + concatenation
fun sum(a: Int, b: Int): Int { return a + b }
val greeting = "Hi, " + name

// ✅ expression function + template
fun sum(a: Int, b: Int) = a + b
val greeting = "Hi, $name"
```

---

## §6 Functions & Control Flow

Use `when` as an expression, and default parameters instead of overloads.

```kotlin
// ❌ overloads + statement-style branching
fun connect(host: String) = connect(host, 443)
fun connect(host: String, port: Int) { /* ... */ }

// ✅ default parameter, when as expression
fun connect(host: String, port: Int = 443) { /* ... */ }
val label = when (state) { is Loading -> "Loading"; is Error -> "Error"; else -> "Ready" }
```

---

## §7 Classes & Architecture

| Use | For |
|---|---|
| `data class` | DTOs |
| `value class` | wrapping primitives |
| `sealed class` | states |

Follow SOLID, Clean Architecture and Dependency Injection.

```kotlin
// ❌ raw primitive and flag-based state
fun load(userId: String, loading: Boolean, error: String?)

// ✅ value class + sealed state
@JvmInline value class UserId(val value: String)
sealed class UiState { object Loading : UiState(); data class Error(val msg: String) : UiState() }
```

---

### Engineering Principles Checklist (per PR)

| Check | Status |
|---|---|
| `val` used by default (§1.4a) | ☐ |
| No `!!` (§1.4b) | ☐ |
| No hardcoded values (§1.4c) | ☐ |
| Coroutines, not threads (§1.4d) | ☐ |
| No `GlobalScope` (§1.4e) | ☐ |
| Sealed classes for state (§1.4f) | ☐ |
| Structured concurrency (§1.4g) | ☐ |
| DTOs are data classes; Flow for streams (§1.5) | ☐ |
| Expression functions and string templates used (§3) | ☐ |
| `when` as expression; default parameters over overloads (§6) | ☐ |
| data / value / sealed classes used appropriately; SOLID, Clean Architecture, DI (§7) | ☐ |
