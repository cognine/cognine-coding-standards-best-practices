---
name: angular-commenting-documentation
description: >
  Apply this skill when working on Angular projects that need guidance on
  code commenting or project documentation. Use this when a user asks how
  to comment a component/service/directive/pipe/guard/interceptor, how to
  document @Input()/@Output() properties, what to document at the project
  level, or how to comment RxJS pipelines. Also trigger when reviewing code
  for missing component descriptions, undocumented @Input()/@Output()
  properties, missing JSDoc on service methods, or a project missing
  required documentation artifacts.
---

# Angular Commenting & Documentation Standards

Covers: inline commenting rules, component/function documentation, and
required project-level documentation — mapped to §4 (Commenting and
Documentation Standards) of the Coding Standards & Best Practices (Angular)
document.

---

## §4.1 Inline Commenting Standards

- Write comments only when the intent of the code is not obvious; avoid
  comments that simply repeat what the code does.
- Use comments to explain *why* a particular approach or logic was chosen.
- Complex business logic in services, state (NgRx/Signals), or utilities must
  include comments explaining the reasoning.
- State management (actions, reducers, effects, or signals) must include
  comments describing the state change purpose.
- Remove outdated comments, commented-out code, and debugging logs before
  merging to production.
- Keep comments and documentation up to date whenever related code is
  modified.

```ts
// ❌ Comment that repeats the code
// set loading to true
this.loading.set(true);

// ✅ Comment explains why
// Show the skeleton loader immediately so users see progress feedback
// during the (potentially slow) initial data fetch
this.loading.set(true);
```

## §4.2 Component and Function Documentation

- All reusable components must include a brief description of their purpose
  at the top of the class file.
- All `@Input()` properties must be documented with type, required status,
  and default values.
- All `@Output()` events must be documented with expected payload structure.
- Services must include JSDoc comments for public methods (`@param`,
  `@returns`).
- API service methods must document the endpoints they interact with.
- Utility functions must include usage examples if the logic is non-trivial.
- Complex RxJS pipelines should include comments explaining operator usage.
- Guards and interceptors must document their purpose and behavior.

```ts
/**
 * Displays a paginated list of orders for the current user.
 */
@Component({ selector: 'app-order-list', standalone: true })
export class OrderListComponent {
  /** The user id whose orders are displayed. Required. */
  userId = input.required<string>();

  /** Emitted when an order row is selected; payload is the selected order id. */
  orderSelected = output<string>();
}

/**
 * Fetches a page of orders for a given user.
 * @param userId - the user to fetch orders for
 * @param page - zero-based page index
 * @returns an observable of the requested order page
 */
getOrders(userId: string, page: number): Observable<Order[]> {
  // GET /api/users/:userId/orders?page=:page
  return this.http.get<Order[]>(`/api/users/${userId}/orders`, { params: { page } });
}
```

## §4.3 Project-Level Documentation

All Angular projects must include:

- Requirements Documents
- UI/UX Guidelines or Design System (if applicable)
- Architecture Diagram (module structure, data flow)
- API Integration Documentation
- Deployment Strategy (build, environments, hosting)
- README.md (setup, scripts, environment variables)
- State Management Flow (NgRx/Signals architecture, data flow)
- Routing Structure Documentation (lazy loading, guards, navigation flow)

---

### Commenting & Documentation Checklist (per PR)

| Check | Status |
|---|---|
| Comments explain *why*, not just restate the code | ☐ |
| Complex business logic/state changes have explanatory comments | ☐ |
| No outdated comments, commented-out code, or debug logs left in | ☐ |
| Reusable components have a top-of-file purpose description | ☐ |
| Every `@Input()`/`input()` is documented with type, required status, default | ☐ |
| Every `@Output()`/`output()` documents its payload | ☐ |
| Public service methods have JSDoc (`@param`, `@returns`) | ☐ |
| API service methods document the endpoint they call | ☐ |
| Complex RxJS pipelines are commented | ☐ |
| Guards/interceptors document their purpose and behavior | ☐ |
| README, architecture diagram, and API docs are current | ☐ |
