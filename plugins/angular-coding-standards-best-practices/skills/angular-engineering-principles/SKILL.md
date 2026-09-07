---
name: angular-engineering-principles
description: >
  Apply this skill when working on Angular projects that need guidance on
  core engineering principles, mandatory coding standards, Angular-specific
  style rules (indentation, brace style, imports, typing, RxJS patterns), or
  modern Angular 17-20.x conventions (standalone components, signals,
  inject(), input()/output()). Use this when a user asks how a piece of
  Angular code should be structured or styled, whether to use NgModules vs.
  standalone components, or how to handle RxJS subscriptions. Also trigger
  when reviewing Angular code for baseline engineering quality or outdated
  patterns.
---

# Angular Core Engineering Principles

Covers: the six core principles the standards framework is built on, mandatory
coding standards, Angular-specific style rules, modern Angular 17-20.x
conventions, and recommended practices — mapped to §1.3 (Core Engineering
Principles), §1.4 (Mandatory Coding Standards, including "Angular Specific
Coding Standards" and "Angular 17-20.x updates"), and §1.5 (Recommended
Practices) of the Coding Standards & Best Practices (Angular) document.

---

## §1.3 Core Engineering Principles

| Principle | What it means |
|---|---|
| Readability | Code must be clear, self-documenting, and easy to follow by any team member |
| Maintainability | Code must support long-term evolution with minimal rework |
| Consistency | Follow Angular conventions uniformly across all modules |
| Security | Apply secure coding practices at every layer of the application |
| Testability | All code must be designed for automated unit and integration testing |
| Modularity | Components must be loosely coupled and independently deployable |

## §1.4 Mandatory Coding Standards

- Follow language-specific coding conventions.
- Avoid hardcoded configurations.
- Implement proper exception handling.
- Maintain consistent naming conventions.
- Avoid duplicated code.
- Maintain separation of concerns.
- Ensure secure handling of sensitive data.
- No direct API calls in components.
- Maintain structure.

### Angular Specific Coding Standards

- Use 2-space indentation (no tabs); max line length 120 characters.
- Use K&R brace style: opening brace on the same line.
- Avoid wildcard (`*`) imports; import only what is required.
- File length: aim under 300–400 lines; method length: prefer under 30–50
  lines.
- Maintain class member order: static → inputs/outputs → public → private →
  constructor → lifecycle hooks → methods.
- Avoid hardcoded values — use constants, enums, or environment configuration.
- Never ignore errors; implement proper error handling using RxJS
  (`catchError`).
- Prefer immutable data; use `readonly` and avoid direct mutation.
- Avoid `any`; use strict typing and interfaces.
- Avoid returning `null`; prefer `undefined` and optional chaining.
- Avoid nested subscriptions; use RxJS operators (`switchMap`, `map`, etc.).
- Ensure proper subscription cleanup (`takeUntil`, `AsyncPipe`).
- Use TypeScript generics where applicable.
- One blank line between methods; maintain consistent spacing throughout code.

```ts
// ❌ Wildcard import, `any`, nested subscription, no cleanup
import * as _ from 'lodash';

getUser(id: any) {
  this.userService.getUser(id).subscribe(user => {
    this.orderService.getOrders(user.id).subscribe(orders => {
      this.orders = orders;
    });
  });
}

// ✅ Named import, strict typing, flattened with switchMap, cleaned up
import { pick } from 'lodash';

getUser(id: string) {
  this.userService.getUser(id).pipe(
    switchMap(user => this.orderService.getOrders(user.id)),
    takeUntil(this.destroy$),
  ).subscribe(orders => {
    this.orders = orders;
  });
}
```

### Angular 17-20.x Updates

- Use standalone components instead of NgModules to simplify structure and
  reduce boilerplate.
- Use `bootstrapApplication` instead of `AppModule` for modern Angular app
  initialization.
- Use Signals for simple and efficient local state management instead of
  RxJS where applicable.
- Use modern template syntax like `@if` and `@for` instead of structural
  directives.
- Use `inject()` and functional providers instead of constructor-based
  dependency injection.
- Use `loadComponent` for lazy loading components instead of `loadChildren`.
- Use `input()` and `output()` functions instead of `@Input`/`@Output`
  decorators.
- Use SSR for better performance and SEO, and guard browser-specific APIs
  with platform checks.
- Use Signal Store for simpler and scalable state management instead of NgRx
  when appropriate.
- Use `computed()` for deriving reactive values without side effects or
  manual updates.
- Use `effect()` for handling side effects like logging or API calls, not for
  state transformations.

```ts
// ❌ NgModule + @Input/@Output + constructor injection + *ngIf
@Component({ selector: 'app-cart', template: `<div *ngIf="isOpen">...</div>` })
export class CartComponent {
  @Input() isOpen: boolean;
  @Output() close = new EventEmitter<void>();
  constructor(private cartService: CartService) {}
}

// ✅ Standalone + input()/output() + inject() + @if
@Component({
  selector: 'app-cart',
  standalone: true,
  template: `@if (isOpen()) { <div>...</div> }`,
})
export class CartComponent {
  private cartService = inject(CartService);
  isOpen = input(false);
  close = output<void>();
}
```

## §1.5 Recommended Practices

- Prefer composition over inheritance.
- Write self-documenting code.
- Maintain small and focused methods.
- Keep modules loosely coupled and highly cohesive.

---

### Engineering Principles Checklist (per PR)

| Check | Status |
|---|---|
| No hardcoded configuration; secure handling of sensitive data | ☐ |
| No direct API calls in components | ☐ |
| 2-space indentation, ≤120 char lines, K&R braces | ☐ |
| No wildcard imports | ☐ |
| Files under ~300-400 lines; methods under ~30-50 lines | ☐ |
| Class members ordered: static → inputs/outputs → public → private → constructor → lifecycle → methods | ☐ |
| Errors handled via RxJS `catchError`, never swallowed | ☐ |
| No `any`; strict typing/interfaces used | ☐ |
| No nested subscriptions; flattened with `switchMap`/`map` | ☐ |
| Every subscription has cleanup (`takeUntil`, `AsyncPipe`, etc.) | ☐ |
| New components are standalone, using `inject()`, `input()`/`output()`, `@if`/`@for` | ☐ |
| Composition preferred over inheritance; methods stay small and focused | ☐ |
