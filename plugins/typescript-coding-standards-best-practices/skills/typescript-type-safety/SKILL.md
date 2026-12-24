---
name: typescript-type-safety
description: >
  Apply this skill when writing or reviewing TypeScript that involves type
  annotations: whether to use any or unknown, how to type object shapes
  (interface vs inline type), whether a function needs an explicit return type,
  how to write reusable generic functions, or how to configure tsconfig strict
  mode. Also trigger when a user asks "should I use any?", "how do I type this
  object?", "why is strict mode needed?", or when reviewing a PR for weak typing.
---

# TypeScript Type Safety

Covers: avoiding `any`, preferring `unknown`, explicit return types, interfaces for
object structures, generics, and strict compiler mode — mapped to the headings
"Avoid using any", "Use unknown instead of any when possible", "Define function return
types", "Use interfaces for object structures", "Use generics for reusable functions"
and "Use strict TypeScript mode" of the TypeScript Coding Standards document.

---

## Avoid using any

`any` switches off type checking for that value. Describe the shape with an interface.

```ts
// ❌
let user: any

// ✅
interface User {
  id: number
  name: string
}
let user: User
```

---

## Use unknown instead of any when possible

When the type really is not known up front, use `unknown`: it forces a type check
before the value is used.

```ts
// ❌
let data: any
console.log(data.length)

// ✅
let data: unknown
if (typeof data === "string") {
  console.log(data.length)
}
```

---

## Define function return types

Declare the return type on every function; it documents intent and catches mistakes.

```ts
// ❌
function getTotal(price: number, qty: number) {
  return price * qty
}

// ✅
function getTotal(price: number, qty: number): number {
  return price * qty
}
```

---

## Use interfaces for object structures

Name object shapes with an interface rather than writing the shape inline.

```ts
// ❌
let user: { id: number; name: string }

// ✅
interface User {
  id: number
  name: string
}
let user: User
```

---

## Use generics for reusable functions

Use a type parameter so one function works safely across types, instead of `any`.

```ts
// ❌
function identity(value: any) {
  return value
}

// ✅
function identity<T>(value: T): T {
  return value
}
```

---

## Use strict TypeScript mode

Enable strict mode so potential errors are caught at compile time.

```jsonc
// ❌ tsconfig.json
{ "compilerOptions": {} }

// ✅ tsconfig.json
{ "compilerOptions": { "strict": true } }
```

---

### Type Safety Checklist (per PR)

| Check | Status |
|---|---|
| No `any` annotations (use an interface, `unknown` or a generic) | ☐ |
| Truly unknown values are typed `unknown` and narrowed before use | ☐ |
| Every function declares its return type | ☐ |
| Object shapes use a named interface, not inline types | ☐ |
| Reusable functions use generics | ☐ |
| `tsconfig.json` sets `"strict": true` | ☐ |
