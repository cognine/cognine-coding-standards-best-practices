---
name: nextjs-engineering-principles
description: >
  Apply this skill when writing or reviewing any Next.js code and the question is
  about baseline engineering expectations: core principles (readability,
  maintainability, consistency, security, testability, modularity), mandatory
  standards (TypeScript everywhere, thin API route handlers, services layer,
  repository pattern, NEXT_PUBLIC_ exposure), or recommended practices
  (composition over inheritance, small focused methods). Also trigger when asked
  "what are our Next.js mandatory standards?" or when reviewing code for
  duplication, hardcoded config, or poor exception handling.
---

# Next.js Engineering Principles

Covers: core principles, mandatory standards, recommended practices — mapped to
§1.3, §1.4 and §1.5 of the Next.js Open Source Coding Standards document.

---

## §1.3 Core principles

| Principle | What it means when coding |
|---|---|
| Readability | Code is clear and understandable at a glance |
| Maintainability | Code supports long-term evolution |
| Consistency | Standard conventions are followed everywhere |
| Security | Secure coding practices are always applied |
| Testability | Code can be covered by automated/unit tests |
| Modularity | Components are loosely coupled |

---

## §1.4 Mandatory standards (generic)

- Follow language-specific coding conventions and keep naming consistent.
- No hardcoded configuration — read it from environment/config.
- Handle exceptions properly; never swallow them silently.
- Do not duplicate code; extract shared logic.
- Keep concerns separated (UI, business logic, data access).
- Handle sensitive data securely.

```ts
// ❌ hardcoded config + silent catch
const API_URL = 'https://prod.example.com'
try { await load() } catch (e) {}

// ✅ config from env, error handled
const API_URL = process.env.API_URL
try { await load() } catch (e) { logger.error(e); throw new AppError('LOAD_FAILED') }
```

## §1.4 Next.js-specific mandatory standards

| Rule | Detail |
|---|---|
| TypeScript everywhere | Entire codebase is TypeScript for type safety and maintainability |
| Thin route handlers | Business logic lives in the services layer; API route handlers stay thin |
| Repository pattern | Data access is abstracted from business logic via repositories |
| Client-safe env only | Only safe variables are exposed to the client via `NEXT_PUBLIC_`; secrets never reach frontend code |

```ts
// ❌ logic + DB inside the handler
export async function POST(req: Request) {
  const body = await req.json()
  return Response.json(await prisma.user.create({ data: body }))
}

// ✅ handler delegates to a service
export async function POST(req: Request) {
  const input = createUserSchema.parse(await req.json())
  return Response.json(await userService.createUser(input), { status: 201 })
}
```

## §1.5 Recommended practices

- Prefer composition over inheritance.
- Write self-documenting code.
- Keep methods small and focused.
- Keep modules loosely coupled and highly cohesive.

---

### Engineering Principles Checklist (per PR)

| Check | Status |
|---|---|
| Follows naming/coding conventions consistently (§1.4) | ☐ |
| No hardcoded configuration (§1.4) | ☐ |
| Exceptions handled properly (§1.4) | ☐ |
| No duplicated code (§1.4) | ☐ |
| Separation of concerns maintained (§1.4) | ☐ |
| Sensitive data handled securely (§1.4) | ☐ |
| TypeScript used throughout (§1.4) | ☐ |
| Business logic in services, route handlers thin (§1.4) | ☐ |
| Repository pattern used for data access (§1.4) | ☐ |
| Only safe vars use `NEXT_PUBLIC_`; no secrets in frontend (§1.4) | ☐ |
| Composition preferred; small, cohesive, loosely coupled modules (§1.5) | ☐ |
