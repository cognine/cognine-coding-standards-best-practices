---
name: typescript-code-style
description: >
  Apply this skill when writing or reviewing everyday TypeScript code style:
  const vs let, arrow functions vs function declarations, avoiding deep nesting
  with early returns, destructuring, replacing magic numbers with named constants,
  and async/await vs .then chains. Trigger on questions like "how should I
  structure this if block?", "should this be const?", "arrow function or function
  keyword?", "how do I avoid magic numbers?", or when reviewing TypeScript for
  readability.
---

# TypeScript Code Style

Covers: `const`, arrow functions, early returns, destructuring, magic numbers and
async/await — mapped to the headings "Use const instead of let when values don't
change", "Prefer arrow functions", "Avoid deep nesting", "Use destructuring", "Avoid
magic numbers" and "Use async/await instead of then" of the TypeScript Coding
Standards document.

---

## Use const instead of let when values don't change

`const` blocks reassignment, which makes code safer.

```ts
// ❌
let MAX_USERS = 100
MAX_USERS = 200

// ✅
const MAX_USERS = 100
```

---

## Prefer arrow functions

Arrow functions are shorter and keep the surrounding `this` context.

```ts
// ❌
function add(a: number, b: number) {
  return a + b
}

// ✅
const add = (a: number, b: number): number => a + b
```

---

## Avoid deep nesting

Use early returns so the main path stays flat.

```ts
// ❌
if (user) {
  if (user.isActive) {
    processUser(user)
  }
}

// ✅
if (!user?.isActive) return
processUser(user)
```

---

## Use destructuring

Pull properties out of an object in one statement.

```ts
// ❌
const name = user.name
const email = user.email

// ✅
const { name, email } = user
```

---

## Avoid magic numbers

Give hard-coded values a named constant.

```ts
// ❌
if (age > 18) {
  allowAccess()
}

// ✅
const MIN_AGE = 18
if (age > MIN_AGE) {
  allowAccess()
}
```

---

## Use async/await instead of then

`async/await` reads better than promise chains.

```ts
// ❌
fetchData().then(data => console.log(data))

// ✅
const data = await fetchData()
console.log(data)
```

---

### Code Style Checklist (per PR)

| Check | Status |
|---|---|
| Values that never change use `const` | ☐ |
| Functions are arrow functions | ☐ |
| Nesting is flattened with early returns | ☐ |
| Object properties are destructured | ☐ |
| No magic numbers; named constants used | ☐ |
| Async code uses `async/await`, not `.then` | ☐ |
