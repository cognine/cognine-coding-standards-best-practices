---
name: angular-architecture-security-performance
description: >
  Apply this skill when working on Angular projects that need guidance on
  architecture and design principles (SOLID, dependency injection,
  separation of concerns), secure coding (credentials, DOM sanitization,
  token storage, route guards, RBAC), or performance (lazy loading, OnPush,
  Signals, virtual scrolling, trackBy). Use this when a user asks how to
  structure a feature architecturally, how to secure a credential/token/
  DOM-injection point, or how to make a component/list render faster. Also
  trigger when reviewing code for layering violations, security issues, or
  performance anti-patterns.
---

# Angular Architecture, Security & Performance

Covers: the Architecture & Design Principles Matrix, Secure Coding
Expectations, and Performance Guidelines — mapped to §5.1, §5.2, and §5.3 of
the Coding Standards & Best Practices (Angular) document.

---

## §5.1 Architecture & Design Principles Matrix

| Principle | Description | Mandatory / Recommended |
|---|---|---|
| SOLID Principles | Ensure maintainable and extensible code | Mandatory |
| Dependency Injection | Follow loose coupling between components | Mandatory |
| Separation of Concerns | Separate business logic, data access, and presentation layers | Mandatory |
| Domain-Driven Design | Model code based on business domain concepts | Recommended |
| Clean Architecture | Maintain independence of business logic from framework | Recommended |
| Modular Architecture | Break the application into logical modules or services | Mandatory |

```ts
// ❌ Tight coupling — concrete dependency instantiated inline
class OrderService {
  private http = new HttpClient(); // not how Angular DI works, but the smell is the same idea
}

// ✅ Dependency injection
@Injectable({ providedIn: 'root' })
class OrderService {
  private http = inject(HttpClient);
}
```

## §5.2 Secure Coding Expectations

**Hard-coded Credentials:**
- Avoid hardcoded credentials in the project.
- Store secrets outside the codebase (environment files, secure storage).
- Use Angular environment configurations (`environment.ts`).
- Never commit API keys, tokens, or credentials to version control.

**General Security:**
- Protect against OWASP Top 10 vulnerabilities.
- Avoid deprecated or insecure libraries.
- Always validate and sanitize user input.
- Use HTTPS for all API communication.

**Angular-Specific Security Practices:**
- Never expose sensitive data in frontend code.
- Use HTTP interceptors for secure token handling.
- Prefer `sessionStorage` over `localStorage` for sensitive tokens (if
  required).
- Avoid direct DOM manipulation (`ElementRef`, `innerHTML`) without
  sanitization.
- Use Angular's built-in `DomSanitizer` when necessary.
- Implement route guards for authentication and authorization.
- Enforce role-based access control (RBAC) at the UI level.
- Regularly audit dependencies using `npm audit`.

```ts
// ❌ Raw innerHTML assignment, token in localStorage
this.el.nativeElement.innerHTML = untrustedHtml;
localStorage.setItem('authToken', token);

// ✅ Sanitized HTML; token in sessionStorage
this.el.nativeElement.innerHTML = this.sanitizer.sanitize(SecurityContext.HTML, untrustedHtml);
sessionStorage.setItem('authToken', token);
```

```ts
// ✅ Route guard for a protected feature
export const authGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);
  return auth.isAuthenticated() ? true : router.parseUrl('/login');
};

export const routes: Routes = [
  { path: 'dashboard', canActivate: [authGuard], loadComponent: () => import('./dashboard.component') },
];
```

## §5.3 Performance Guidelines

- Implement lazy loading for feature modules.
- Use standalone components and route-level loading (Angular 17+).
- Optimize bundle size using code splitting and dynamic imports.
- Avoid unnecessary change detection cycles.
- Use OnPush change detection strategy.
- Prefer Signals or efficient state management over heavy RxJS usage where
  possible.
- Optimize large lists using virtual scrolling (CDK Virtual Scroll).
- Use `trackBy` in `*ngFor` to improve rendering performance.
- Avoid heavy logic in templates; move logic to the component class.
- Cache API responses where applicable.

```ts
// ❌ Default change detection, no trackBy
@Component({ selector: 'app-user-list', template: `<div *ngFor="let u of users">{{u.name}}</div>` })
export class UserListComponent { users: User[]; }

// ✅ OnPush + trackBy
@Component({
  selector: 'app-user-list',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<div *ngFor="let u of users; trackBy: trackById">{{u.name}}</div>`,
})
export class UserListComponent {
  users: User[];
  trackById(_: number, user: User) { return user.id; }
}
```

---

### Architecture, Security & Performance Checklist (per PR)

| Check | Status |
|---|---|
| Mandatory matrix principles (SOLID, DI, SoC, Modular Architecture) are followed | ☐ |
| No hardcoded credentials; secrets live in `environment.ts` | ☐ |
| User input is validated/sanitized; all API calls use HTTPS | ☐ |
| No deprecated/insecure libraries introduced | ☐ |
| Sensitive tokens use `sessionStorage`, not `localStorage` | ☐ |
| `innerHTML`/`ElementRef` manipulation goes through `DomSanitizer` | ☐ |
| Protected routes have `canActivate` guards; RBAC enforced at the UI level | ☐ |
| Dependencies audited with `npm audit` | ☐ |
| Feature routes are lazy-loaded | ☐ |
| Components use OnPush change detection | ☐ |
| `*ngFor` uses `trackBy` | ☐ |
| Large lists use CDK Virtual Scroll | ☐ |
| Heavy computation lives in the component class, not the template | ☐ |
