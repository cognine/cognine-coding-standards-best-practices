---
name: mvc-naming-conventions
description: Cognine's ASP.NET Core MVC naming conventions for controllers, action methods, ViewModels, service and repository interfaces/implementations, DTOs, validators, Razor views and partials, middleware, filters, plus the C# identifier quick reference (PascalCase classes/methods/properties, I-prefixed interfaces, Async suffix, camelCase locals, _camelCase private fields, UPPER_SNAKE_CASE constants, PascalCase enum members). Use this skill whenever creating, naming, renaming, or reviewing any class, file, view, method, field, or constant in an ASP.NET Core MVC solution, and whenever the user asks whether names follow the standard. Apply automatically without being asked.
---

# Cognine ASP.NET Core MVC — Naming Conventions

Consistent naming makes the code self-documenting. Apply these rules every time you create or
rename something. If existing code violates a rule, flag it in review rather than silently
copying the violation.

## File & class naming — MVC elements

| Element | Convention | Example |
|---|---|---|
| Controller | PascalCase + `Controller` suffix | `EmployeesController.cs` |
| Action method | PascalCase, HTTP verb implied by attribute | `Index`, `Create`, `Edit`, `Delete`, `GetById` |
| ViewModel | Feature + `ViewModel` | `EmployeeCreateViewModel.cs` |
| Service interface | `I` + Feature + `Service` | `IEmployeeService.cs` |
| Service implementation | Feature + `Service` | `EmployeeService.cs` |
| Repository interface | `I` + Entity + `Repository` | `IEmployeeRepository.cs` |
| Repository implementation | Entity + `Repository` | `EmployeeRepository.cs` |
| DTO | Feature + `Dto` | `EmployeeCreateDto.cs`, `EmployeeDto.cs` |
| Validator | DTO name (minus `Dto`) + `Validator` | `EmployeeCreateValidator.cs` |
| Razor view | Matches action name **exactly** | `Create.cshtml`, `Index.cshtml` |
| Partial view | `_` prefix + PascalCase | `_EmployeeRow.cshtml` |
| Middleware | Descriptor + `Middleware` | `ExceptionHandlingMiddleware.cs` |
| Filter | Descriptor + `Filter` | `ValidateModelFilter.cs` |
| Private field | `_camelCase` | `_employeeService`, `_logger` |
| Constant | `UPPER_SNAKE_CASE` | `MAX_PAGE_SIZE`, `DEFAULT_TIMEOUT_MS` |

Notes that commonly trip people up:

- Controller names are **plural** resource names (`EmployeesController`, `DepartmentsController`),
  and the matching view folder is `Views/Employees/`.
- Action names carry no verb prefix — `[HttpPost] Create(...)`, not `PostCreate(...)`. The HTTP
  verb comes from the attribute.
- The view file name must equal the action name so `return View(vm)` resolves without a string
  argument. Avoid `return View("SomeOtherName", vm)` unless genuinely sharing a view.
- One ViewModel per view; group them in a feature folder: `ViewModels/Employee/`.
- Constants are `UPPER_SNAKE_CASE` in this standard (this differs from the general Microsoft
  guideline — follow this standard for MVC projects).

## C# identifier quick reference

| Identifier | Convention | Example |
|---|---|---|
| Class / Record | PascalCase | `EmployeeService`, `PagedResultDto` |
| Interface | `I` + PascalCase | `IEmployeeService`, `IUnitOfWork` |
| Method | PascalCase verb phrase | `GetPagedAsync`, `CreateEmployee` |
| Async method | PascalCase + `Async` suffix | `GetByIdAsync`, `SaveChangesAsync` |
| Property | PascalCase | `EmployeeId`, `IsActive`, `CreatedAt` |
| Local variable | camelCase | `employeeId`, `totalCount`, `isValid` |
| Private field | `_camelCase` | `_service`, `_logger`, `_context` |
| Constant | `UPPER_SNAKE_CASE` | `MAX_RETRY_COUNT`, `DEFAULT_PAGE_SIZE` |
| Enum member | PascalCase | `EmployeeStatus.Active`, `LeaveType.Annual` |

Exception (consistent with the Thin Controller examples in `mvc-controllers-viewmodels`): MVC controller **action methods** that return `Task<IActionResult>` keep the bare
action name (`Index`, `Create`) without an `Async` suffix, because the suffix would leak into
the route and view name. Every other async method (services, repositories, helpers) takes the
`Async` suffix.

## Test naming

Test methods follow `MethodName_Scenario_ExpectedResult`, e.g.
`CreateAsync_DuplicateEmail_ThrowsDomainException` (see the `mvc-unit-testing` skill).

## Review checklist

- [ ] Every controller ends in `Controller` and is plural; its view folder matches.
- [ ] Every view file matches its action; every partial starts with `_`.
- [ ] Service/repository interface + implementation pairs follow `IXService`/`XService`,
      `IXRepository`/`XRepository`.
- [ ] DTOs end in `Dto`, ViewModels in `ViewModel`, validators in `Validator`,
      middleware in `Middleware`, filters in `Filter`.
- [ ] Private fields `_camelCase`, constants `UPPER_SNAKE_CASE`, async methods end `Async`
      (except controller actions).
