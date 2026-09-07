---
name: angular-testing-standards
description: >
  Apply this skill when working on Angular projects that need guidance on
  testing strategy. Use this when a user asks what to unit/component/E2E
  test, how to mock HTTP calls in a test, what test naming/coverage
  conventions apply, or what test types (unit/integration/API/component/
  E2E) are mandatory vs. recommended. Also trigger when reviewing test
  files for mocking, coverage, or cross-browser/responsive testing
  compliance.
---

# Angular Testing Standards

Covers: testing requirements by type and Angular-specific testing practices —
mapped to §10 (Testing Standards) of the Coding Standards & Best Practices
(Angular) document.

---

## §10.1 Test Types

| Test Type | Requirement |
|---|---|
| Unit Testing | Mandatory (services, utilities, business logic) |
| Integration Testing | Recommended (component + service interaction) |
| API Testing | Recommended (HTTP services with mocked backend) |
| End-to-End Testing | Recommended (critical user flows using Cypress/Playwright) |
| Component Testing | Mandatory (UI behavior, inputs/outputs, DOM rendering) |

## §10.2 Angular Testing Practices

- Use Jest or Karma + Jasmine for unit and component testing; aim for ≥ 80%
  code coverage.
- Use Angular Testing Library / Cypress / Playwright for DOM, component, and
  E2E testing.
- Test across major browsers (Chrome, Firefox, Safari, Edge) before release.
- Validate responsive behavior across breakpoints using Angular layouts/CSS
  frameworks on real devices or emulators.
- Mock API calls using `HttpTestingController` and ensure all service
  integrations are tested.
- Verify routing, guards, and lazy-loaded modules function correctly.
- Ensure proper handling of async flows (RxJS, Signals, Observables) in
  tests.
- Maintain clean test structure with isolated, deterministic, and
  maintainable test cases.

```ts
// ❌ Real HTTP call, no isolation
it('loads users', async () => {
  const users = await firstValueFrom(service.getUsers());
  expect(users.length).toBeGreaterThan(0);
});

// ✅ HttpTestingController mock, isolated and deterministic
it('loads users', () => {
  service.getUsers().subscribe(users => expect(users.length).toBe(2));
  const req = httpMock.expectOne('/api/users');
  req.flush([{ id: '1' }, { id: '2' }]);
});
```

```ts
// ✅ Component test verifying inputs/outputs and DOM rendering
it('emits orderSelected when a row is clicked', () => {
  const fixture = TestBed.createComponent(OrderListComponent);
  fixture.componentRef.setInput('userId', 'u1');
  const spy = jest.fn();
  fixture.componentInstance.orderSelected.subscribe(spy);
  fixture.detectChanges();

  fixture.debugElement.query(By.css('.order-row')).triggerEventHandler('click');
  expect(spy).toHaveBeenCalledWith('order-1');
});
```

---

### Testing Checklist (per PR)

| Check | Status |
|---|---|
| New services/utilities/business logic have unit tests | ☐ |
| New/changed components have component tests (inputs/outputs, DOM rendering) | ☐ |
| API calls in tests are mocked via `HttpTestingController` | ☐ |
| Routing, guards, and lazy-loaded modules are covered where changed | ☐ |
| Async flows (RxJS/Signals/Observables) are properly awaited/flushed in tests | ☐ |
| Test cases are isolated, deterministic, and don't depend on execution order | ☐ |
| Coverage stays at or above 80% for touched code | ☐ |
| Critical user flows have E2E coverage (Cypress/Playwright) where applicable | ☐ |
| Cross-browser/responsive behavior verified before release | ☐ |
