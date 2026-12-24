---
name: nextjs-testing-standards
description: >
  Apply this skill when writing, reviewing or planning tests in a Next.js project:
  Jest, React Testing Library, MSW, test file naming/placement, describe/it
  structure, mocking, isolation, coverage targets (80%), which test types are
  mandatory (unit, API) vs recommended (integration, E2E). Trigger when asked
  "how should I test this service/hook/component?" or when a PR changes behavior
  without tests.
---

# Next.js Testing Standards

Covers: test types and unit-testing conventions — mapped to §10 (10.1–10.2) of the
Next.js Open Source Coding Standards document.

---

## §10.1 Test types

| Type | Requirement |
|---|---|
| Unit | Mandatory |
| API | Mandatory |
| Integration | Recommended |
| End-to-End | Recommended |

## §10.2 Unit testing conventions

- Jest is the primary framework; React Testing Library for components and interactions; MSW to mock API requests.
- Test files are `.test.ts` / `.test.tsx`, placed beside the source or in `__tests__`.
- Write unit tests for services, utilities, hooks and reusable components.
- One piece of functionality per test, with clear descriptive names; group with `describe`, cases with `it`/`test`.
- Mock external APIs/services; no real databases or external services in unit tests.
- Reset mocks and test data between tests.
- Cover success paths and error/edge cases (invalid input, empty data).
- Tests run automatically in development and CI/CD; keep ≥ 80% coverage and all tests passing before merge.
- Add or update tests whenever behavior changes.

```ts
// ❌ real call, multiple concerns, vague name, no cleanup
test('works', async () => {
  const u = await fetch('https://api.example.com/users/1')
  expect(u).toBeTruthy()
})

// ✅
describe('userService.getUser', () => {
  afterEach(() => jest.resetAllMocks())
  it('returns the user when the repository finds one', async () => {
    userRepository.findById.mockResolvedValue({ id: 1, name: 'Asha' })
    await expect(userService.getUser(1)).resolves.toEqual({ id: 1, name: 'Asha' })
  })
  it('throws NotFoundError for an unknown id', async () => {
    userRepository.findById.mockResolvedValue(null)
    await expect(userService.getUser(99)).rejects.toThrow(NotFoundError)
  })
})
```

---

### Testing Checklist (per PR)

| Check | Status |
|---|---|
| Unit tests added/updated for services, utils, hooks, components (§10.2) | ☐ |
| API tests present (§10.1) | ☐ |
| Jest + RTL + MSW used (§10.2) | ☐ |
| Files named `.test.ts(x)` and co-located / in `__tests__` (§10.2) | ☐ |
| One behavior per test; `describe`/`it` grouping (§10.2) | ☐ |
| External services mocked; no real DB (§10.2) | ☐ |
| Mocks reset between tests (§10.2) | ☐ |
| Success, error and edge cases covered (§10.2) | ☐ |
| Coverage ≥ 80% and all tests pass in CI (§10.2) | ☐ |
