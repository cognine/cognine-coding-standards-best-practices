---
name: nextjs-architecture-design
description: >
  Apply this skill when designing, structuring or reviewing Next.js architecture:
  layered flow (API Routes → Services → Repositories → Database), SOLID, dependency
  injection, separation of concerns, thin API route handlers, Zod input validation,
  consistent API response formats and status codes, repository vs service
  responsibilities, and wrapping third-party integrations. Trigger on questions like
  "where should this logic go?", "how should this route handler look?", or when
  reviewing a route that talks to the DB or an external API directly.
---

# Next.js Architecture & Design Principles

Covers: the architecture principles matrix and Next.js architecture specifics —
mapped to §5.1 and §5.2 of the Next.js Open Source Coding Standards document.
Per §5, these may be adjusted to a client's architecture after discussion with the
Practice Head.

---

## §5.1 Principles matrix

| Principle | Description | Level |
|---|---|---|
| SOLID | Maintainable, extensible code | Mandatory |
| Dependency Injection | Loose coupling between components | Mandatory |
| Separation of Concerns | Separate business logic, data access and presentation | Mandatory |
| Modular Architecture | Break the app into logical modules/services | Mandatory |
| Domain-Driven Design | Model code on business domain concepts | Recommended |
| Clean Architecture | Business logic independent of the framework | Recommended |

## §5.2 Next.js architecture specifics

**Layering:** API Routes → Services → Repositories → Database.

| Layer | Does | Must not |
|---|---|---|
| API route | Handle HTTP request/response, validate input (Zod), return consistent responses/status codes | Hold business logic; call third-party APIs directly |
| Service | Orchestrate repositories and other services; centralize business rules | Instantiate its own dependencies |
| Repository | Read and write data only | Contain business logic |
| Integration client | Wrap external integrations behind a service/client layer | — |

```ts
// ❌ route does everything, service builds its own dependency
export async function GET() {
  const r = await axios.get('https://partner.example.com/data')
  return Response.json(r.data)
}
class OrderService { repo = new OrderRepository() }

// ✅ validated, thin route; injected dependency; integration behind a client
const querySchema = z.object({ page: z.coerce.number().int().positive() })
export async function GET(req: Request) {
  const { page } = querySchema.parse(Object.fromEntries(new URL(req.url).searchParams))
  const data = await partnerService.getData(page)
  return Response.json({ success: true, data }, { status: 200 })
}
class OrderService { constructor(private readonly repo: OrderRepository) {} }
```

Also: each module/file follows SRP; design services/components open for extension
but closed for modification (OCP); return consistent response shapes and correct
HTTP status codes across all endpoints.

---

### Architecture Checklist (per PR)

| Check | Status |
|---|---|
| SOLID, DI and separation of concerns respected (§5.1) | ☐ |
| Logic grouped into modules (§5.1) | ☐ |
| Flow is API Route → Service → Repository → DB (§5.2) | ☐ |
| Each file/module has a single responsibility (§5.2) | ☐ |
| Extension without modifying existing code (OCP) (§5.2) | ☐ |
| Dependencies injected, not instantiated inside services (§5.2) | ☐ |
| Route handlers only do HTTP request/response (§5.2) | ☐ |
| Request input validated with Zod before processing (§5.2) | ☐ |
| Consistent response format and proper status codes (§5.2) | ☐ |
| Repositories contain no business logic (§5.2) | ☐ |
| Business rules live in services (§5.2) | ☐ |
| Third-party APIs wrapped in a service/client layer (§5.2) | ☐ |
