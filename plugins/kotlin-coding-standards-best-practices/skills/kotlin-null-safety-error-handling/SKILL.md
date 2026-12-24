---
name: kotlin-null-safety-error-handling
description: >
  Apply this skill when writing or reviewing Kotlin code that deals with nullable
  values or failures. Use it when a user asks how to handle null, whether `!!` is
  acceptable, how to use safe calls and Elvis, how to wrap a risky call with
  runCatching, or how to handle exceptions from an API call. Also trigger when
  reviewing Kotlin code for `!!`, unchecked nullable access, or unhandled errors.
---

# Kotlin Null Safety & Error Handling

Covers: safe calls, avoiding `!!`, `runCatching` — mapped to §1.4(b) and §5 of the
Kotlin Coding Standards document.

---

## §5 Null Safety

Use safe calls with a default, never the non-null assertion operator.

| Use | Avoid |
|---|---|
| `s?.length ?: 0` | `s!!.length` |

```kotlin
// ❌ crashes with NullPointerException when s is null
val len = s!!.length

// ✅ safe call with default
val len = s?.length ?: 0
```

## §5 Error Handling

Wrap calls that can fail with `runCatching`.

```kotlin
// ❌ unguarded call
val data = api.call()

// ✅ failure captured
val result = runCatching { api.call() }
```

---

### Null Safety & Error Handling Checklist (per PR)

| Check | Status |
|---|---|
| No `!!` anywhere (§1.4b, §5) | ☐ |
| Safe calls and Elvis used for nullable values (§5) | ☐ |
| Fallible calls wrapped with `runCatching` (§5) | ☐ |
