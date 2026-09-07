---
name: vuejs-dependency-governance
description: >
  Apply this skill when working on Vue.js projects that need guidance on
  choosing, approving, or auditing npm dependencies. Use this when a user
  asks which library to use for a given purpose (routing, state
  management, HTTP, UI components, forms, dates, charts, testing), whether
  a library is safe/approved, or whether a package should be replaced. Also
  trigger when reviewing a package.json diff or a new dependency being
  added.
---

# Vue.js Dependency Governance

Covers: the approved library list and the list of libraries to avoid —
mapped to §6 (Commonly Used & Approved Libraries/Dependencies) and §7 (List
of Libraries to Avoid) of the Coding Standards & Best Practices (Vue.js)
document.

---

## §6 Approved Libraries by Purpose

| Category | Library | Purpose |
|---|---|---|
| Routing | Vue Router | Handles client-side routing and navigation between views |
| State Management | Vuex / Pinia | Manages global application state and shared data |
| HTTP Requests | Axios | Performs API calls and handles HTTP requests/responses |
| UI Framework | Vuetify / Element Plus | Pre-built UI components and responsive design system |
| Validation | VeeValidate | Handles form validation and input validation rules |
| Date Handling | Day.js | Date parsing, formatting, and manipulation |
| Utility Functions | Lodash | Reusable utility functions for common operations |
| Charts | Chart.js / ECharts | Data visualization through charts and graphs |
| Testing | Vitest / Jest | Unit and component testing of Vue applications |

Libraries/dependencies must come from trusted repositories, be actively
maintained, and have passed vulnerability scans.

## §7 Libraries to Avoid

| Category | Reason |
|---|---|
| Deprecated libraries | No longer maintained |
| Unverified GitHub packages | Security risk (poor documentation, no updates in <1.5 yrs, many stale issues) |
| Libraries with restrictive licenses | Legal risk |
| Libraries with known vulnerabilities | Security risk |
| Unverified npm packages | Lack of community support, poor documentation, potential security risks |
| DOM manipulation libraries | Conflict with Vue's reactive and virtual DOM approach |

```json
// ❌ jQuery introduced alongside Vue — conflicts with the reactivity system
{
  "dependencies": {
    "jquery": "^3.7.0"
  }
}

// ✅ Vue-native approach — no DOM-manipulation library needed
{
  "dependencies": {
    "vue": "^3.4.0"
  }
}
```

---

### Dependency Governance Checklist (per PR that touches package.json)

| Check | Status |
|---|---|
| New dependency serves a purpose covered by (or genuinely missing from) the approved list | ☐ |
| Dependency comes from a trusted, actively maintained source | ☐ |
| Vulnerability scan (`npm audit`) run with no new high/critical findings | ☐ |
| Not on the libraries-to-avoid list (deprecated, unverified, DOM-manipulation library) | ☐ |
| No jQuery or similar direct-DOM-manipulation library introduced | ☐ |
| License is acceptable for the project | ☐ |
