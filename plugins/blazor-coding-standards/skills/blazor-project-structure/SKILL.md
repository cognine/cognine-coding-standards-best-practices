---
name: blazor-project-structure
description: Cognine's Blazor project and folder layout within Clean Architecture - Blazor is the presentation layer and references the Application layer (services, DTOs) but never Infrastructure (DbContext, repositories) directly; in WASM the client services call the API, in Server they call server-side services. Defines the folders Pages (routable, @page), Components/Common and Components/Feature (reusable, non-routable), Layout, Services (client service interfaces and implementations), State (shared state services), Shared, wwwroot/js (interop modules) and Program.cs. Use whenever creating a Blazor project, adding a page, component, service, state class or JS module, deciding where a file belongs, adding a project reference, or reviewing structure. Complements the layer hook that blocks Infrastructure references and DbContext/repository injection in components.
---

# Cognine Blazor — Project & Folder Layout

Blazor sits in the **presentation layer** of the Clean Architecture solution. It **references
the Application layer** (services, DTOs) but **never Infrastructure** (DbContext, repositories)
directly.

- **Blazor WASM:** the Application-facing services are *client-side services that call the API*.
- **Blazor Server:** the services are *server-side services called directly* — still through
  Application interfaces, never a DbContext or repository in a component.

A companion hook (`hooks/scripts/check_layer_and_di.py`) blocks a Blazor project reference to
Infrastructure (in `.csproj` edits and `dotnet add reference`) and any component that injects a
DbContext, repository, or `IUnitOfWork`.

## Folder layout

```
MyCompany.HR.Blazor/                       // Blazor presentation layer
├── Pages/                                 // Routable components — @page directive
│   ├── Employee/
│   │   ├── EmployeeList.razor             // /employees
│   │   ├── EmployeeList.razor.cs          // Code-behind (optional for complex pages)
│   │   ├── EmployeeDetail.razor           // /employees/{id:int}
│   │   └── EmployeeCreate.razor           // /employees/create
│   ├── Payroll/
│   └── Auth/
│       └── Login.razor
│
├── Components/                            // Reusable non-routable components
│   ├── Common/                            // Generic, domain-agnostic components
│   │   ├── LoadingSpinner.razor
│   │   ├── ConfirmDialog.razor
│   │   ├── Pagination.razor
│   │   ├── DataTable.razor
│   │   └── ErrorBoundary.razor
│   └── Employee/                          // Domain-specific components
│       ├── EmployeeCard.razor
│       ├── EmployeeCard.razor.cs
│       ├── EmployeeCard.razor.css         // Scoped CSS
│       ├── EmployeeForm.razor
│       └── EmployeeSearchBar.razor
│
├── Layout/
│   ├── MainLayout.razor
│   ├── MainLayout.razor.css
│   ├── NavMenu.razor
│   └── NavMenu.razor.css
│
├── Services/                              // Blazor-specific services
│   ├── Interfaces/
│   │   └── IEmployeeClientService.cs      // [WASM] HTTP client service contract
│   └── EmployeeClientService.cs           // [WASM] Calls the backend API
│
├── State/                                 // Shared state management
│   ├── EmployeeState.cs
│   └── AppNotificationState.cs
│
├── Shared/
│   └── AppRouteView.razor                 // Route view with error boundary
│
├── wwwroot/
│   ├── css/   app.css
│   └── js/    app-interop.js              // JS interop helpers
│
└── Program.cs
```

## Placement quick-decision table

| You are writing... | It goes in |
|---|---|
| A component with an `@page` route | `Pages/<Feature>/` |
| A reusable, domain-agnostic component (spinner, dialog, pagination, table) | `Components/Common/` |
| A reusable component tied to one feature | `Components/<Feature>/` |
| Layout or navigation | `Layout/` |
| A [WASM] client that calls the backend API | `Services/` (interface in `Services/Interfaces/`) |
| Shared, cross-component state (AppState pattern) | `State/` |
| A JavaScript interop module | `wwwroot/js/<name>Interop.js` |
| Business logic, DTOs, validators | **Application project** — never in Blazor |
| DbContext, repositories, EF configuration | **Infrastructure project** — never referenced by Blazor |

Rules:

- A component file, its code-behind (`.razor.cs`), and its scoped CSS (`.razor.css`) sit **side by
  side** in the same folder.
- Business rules do not live in components. Components call Application services (Server) or
  client services that call the API (WASM).
- In a .NET 8+ Blazor Web App split into a server project and a `.Client` project, the same rules
  apply to both: neither references Infrastructure from component code.

## Composition root note

The rule is "Blazor never references Infrastructure **directly**". If a Blazor Server project is
also the application host and must call `AddInfrastructure(...)` in `Program.cs`, prefer a separate
host/composition project. If the team decides the Blazor Server project itself is the composition
root, confirm with the user and record it next to the reference — the hook accepts
`<!-- composition-root: WORK-123 reason -->` beside the `ProjectReference`. Components must still
never inject Infrastructure types.
