---
name: naming-conventions
description: Use when designing or reviewing REST route templates/URLs, or naming C# classes, methods, DTOs, validators, or fields in a Web API or FastEndpoints project.
---

# Naming Conventions

## REST URL design

Treat a published URL as a permanent contract — changing it later is a
breaking change. Apply these rules consistently:

| Rule | Pattern | Example |
|---|---|---|
| Resource nouns | Plural, lowercase, kebab-case | `GET /api/v1/employees` |
| Single resource | Add `/{id}` segment | `GET /api/v1/employees/{id:int}` |
| Sub-resources | Nest under parent | `GET /api/v1/employees/{id}/leave-requests` |
| Non-CRUD actions | Verb as sub-path | `POST /api/v1/employees/{id}/activate` |
| Search/filter | Query string params | `GET /api/v1/employees?dept=HR&status=active&page=2&size=25` |
| Versioning | URL segment | `GET /api/v1/employees` vs `/api/v2/employees` |
| Trailing slash | None | `GET /api/v1/employees`, not `.../employees/` |
| Nesting depth | Max 2 levels | Prefer `/api/v1/payslips?employeeId=5` over `/v1/employees/5/payroll/payslips` |

Use nouns for resources; let the HTTP verb (GET/POST/PUT/PATCH/DELETE)
supply the action. Flag any route that uses a verb as a resource name
(e.g. `/api/v1/getEmployees`) or nests more than two levels deep.

## C# naming conventions

| Element | Convention | Example |
|---|---|---|
| Controller class | PascalCase + `Controller` | `EmployeesController` |
| Action method | PascalCase, HTTP verb implied | `GetAll`, `GetById`, `Create`, `Update`, `Delete` |
| FastEndpoint class | Verb + Resource + `Endpoint` | `GetEmployeeListEndpoint`, `CreateEmployeeEndpoint` |
| Request DTO | Feature + `Request` | `CreateEmployeeRequest`, `EmployeeFilterRequest` |
| Response DTO | Feature + `Response` | `EmployeeResponse`, `EmployeeListResponse` |
| Application DTO | Feature + `Dto` (no HTTP context) | `EmployeeDto`, `CreateEmployeeDto` |
| Validator class | Request/DTO + `Validator` | `CreateEmployeeRequestValidator` |
| Private field | `_camelCase` | `_employeeService`, `_logger`, `_mapper` |

When reviewing or generating code, check that:
- HTTP-layer DTOs (`Contracts/Requests`, `Contracts/Responses`) are named
  with `Request`/`Response` suffixes, and are distinct types from the
  Application-layer `Dto` types they map to/from — don't reuse one type
  across both layers.
- FastEndpoints classes are named `<Verb><Resource>Endpoint`, matching the
  operation they perform, not a generic name like `EmployeeEndpoint`.
