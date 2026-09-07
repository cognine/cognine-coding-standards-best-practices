---
name: angular-dependency-governance
description: >
  Apply this skill when working on Angular projects that need guidance on
  choosing, approving, or auditing npm dependencies. Use this when a user
  asks which library to use for a given purpose (routing, state
  management, HTTP, UI components, forms, dates, charts, testing), whether
  a library is safe/approved, or whether a package should be replaced. Also
  trigger when reviewing a package.json diff or a new dependency being
  added.
---

# Angular Dependency Governance

Covers: the approved library list and the list of libraries to avoid — mapped
to §6 (Commonly Used & Approved Libraries/Dependencies) and §7 (List of
Libraries to Avoid) of the Coding Standards & Best Practices (Angular)
document.

---

## §6 Approved Libraries by Purpose

| Category | Library | Purpose |
|---|---|---|
| Routing | Angular Router | Handles client-side routing and navigation between pages |
| State Management | NgRx / Signal Store | Manages global application state and shared data |
| HTTP Requests | Angular HttpClient | Performs API calls and handles HTTP requests/responses |
| UI Framework | Angular Material / PrimeNG / Kendo | Pre-built UI components and responsive design system |
| Validation | Reactive Forms | Handles form validation and input validation rules |
| Date Handling | Day.js / date-fns | Date parsing, formatting, and manipulation |
| Utility Functions | Lodash | Reusable utility functions for common operations |
| Charts | Chart.js / ngx-charts | Data visualization through charts and graphs |
| Testing | Jest / Karma + Jasmine | Unit and component testing of Angular applications |
| E2E Testing | Cypress / Playwright | End-to-end testing |
| State DevTools | NgRx DevTools | Debugging and state inspection |

Libraries/dependencies must come from trusted repositories, be actively
maintained, and have passed vulnerability scans.

## §7 Libraries to Avoid

| Category | Reason |
|---|---|
| Deprecated libraries | No longer maintained |
| Unverified GitHub packages | Security risk (poor documentation, inactive maintenance, unresolved issues) |
| Libraries with restrictive licenses | Legal and compliance risk |
| Libraries with known vulnerabilities | Security risk |
| Unverified npm packages | Lack of community support, poor documentation, potential security risks |
| Direct DOM manipulation libraries | Conflicts with Angular's rendering and change detection (e.g., jQuery) |

```json
// ❌ jQuery introduced alongside Angular — conflicts with change detection
{
  "dependencies": {
    "jquery": "^3.7.0"
  }
}

// ✅ Angular-native approach — no direct DOM manipulation library needed
{
  "dependencies": {
    "@angular/core": "^18.0.0"
  }
}
```

---

### Dependency Governance Checklist (per PR that touches package.json)

| Check | Status |
|---|---|
| New dependency serves a purpose covered by (or genuinely missing from) the approved list | ☐ |
| Dependency comes from a trusted, actively maintained source | ☐ |
| Vulnerability scan run with no new high/critical findings | ☐ |
| Not on the libraries-to-avoid list (deprecated, unverified, DOM-manipulation library) | ☐ |
| No jQuery or similar direct-DOM-manipulation library introduced | ☐ |
| License is acceptable for the project | ☐ |
