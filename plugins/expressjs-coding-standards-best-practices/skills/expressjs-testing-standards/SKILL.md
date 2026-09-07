---
name: expressjs-testing-standards
description: >
  Apply this skill when working on Express.js/Node.js backend projects
  that need guidance on testing strategy. Use this when a user asks what
  to unit test, how to structure/mock a Jest test, what test naming/
  location conventions apply, what coverage threshold is required, or
  what test types (unit/integration/API/E2E) are mandatory vs.
  recommended. Also trigger when reviewing test files for mocking/naming/
  coverage compliance.
---

# Express.js Testing Standards

Covers: testing requirements by type and Express.js unit testing conventions —
mapped to §10 (Testing Standards) of the Coding Standards & Best Practices
(Express Js) document.

---

## §10.1 Test Types

| Test Type | Requirement |
|---|---|
| Unit Testing | Mandatory |
| Integration Testing | Recommended |
| API Testing | Mandatory |
| End-to-End Testing | Recommended |

## §10.2 Express.js Unit Testing Conventions

- Use Jest as the standard testing framework (`"test": "jest --coverage"`).
- Unit tests must run automatically in the CI/CD pipeline before code is
  merged.
- Code must not be merged if unit tests fail.
- Each service, utility, and business logic module must have corresponding
  unit tests.
- Controllers must have unit tests verifying request handling and response
  behavior.
- Repository/database access must be mocked during unit tests (`jest.mock`).
- External services (APIs, queues, email) must be mocked or stubbed.
- Tests must cover both success paths and failure/error scenarios.
- Edge cases and boundary conditions must be included (null, empty string,
  max-length, special characters).
- Test files must follow consistent naming: `*.test.js` or `*.spec.js`.
- Test files are stored in `tests/unit/` and `tests/integration/`.
- Tests must be independent and not rely on execution order (use `beforeEach`
  to clear mocks).
- Tests must not contain hardcoded secrets — use `faker` for test data.
- Minimum coverage threshold: 80% lines and functions (enforced in CI/CD).
- New features must include unit tests in the same PR.
- Bug fixes must include a regression test that reproduces and verifies the fix.
- Avoid real timers, network calls, or file system dependencies in tests (use
  `jest.useFakeTimers()`).

```js
// ❌ Hits the real DB, relies on network, no error-path coverage
test('creates an order', async () => {
  const order = await orderService.create({ items: [1, 2] });
  expect(order.id).toBeDefined();
});

// ✅ Mocked repository, covers success and failure paths, faker test data
jest.mock('../repositories/order.repository');

beforeEach(() => jest.clearAllMocks());

test('creates an order with valid items', async () => {
  orderRepository.save.mockResolvedValue({ id: faker.string.uuid() });
  const order = await orderService.create({ items: [1, 2] });
  expect(order.id).toBeDefined();
});

test('rejects an order with no items', async () => {
  await expect(orderService.create({ items: [] }))
    .rejects.toThrow('ITEMS_REQUIRED');
});
```

---

### Testing Checklist (per PR)

| Check | Status |
|---|---|
| New service/utility/business-logic code has corresponding unit tests | ☐ |
| Controllers have tests verifying request/response behavior | ☐ |
| Repository/DB access is mocked (`jest.mock`), not hitting a real DB | ☐ |
| External services are mocked/stubbed, not called for real | ☐ |
| Both success and failure/error paths are tested | ☐ |
| Edge cases (null, empty, max-length, special chars) are covered | ☐ |
| Test files follow `*.test.js`/`*.spec.js` naming and live in `tests/unit`/`tests/integration` | ☐ |
| Tests don't depend on execution order; mocks cleared in `beforeEach` | ☐ |
| No hardcoded secrets in test data — `faker` used instead | ☐ |
| Coverage stays at or above 80% lines/functions | ☐ |
| New features ship with tests in the same PR; bug fixes ship with a regression test | ☐ |
