---
name: csharp-naming-conventions
description: Cognine C# naming conventions for namespaces, classes, interfaces, methods, properties, fields, variables, parameters, constants, enums, events, async methods, generic parameters, and test names. Use this skill whenever writing, generating, renaming, or reviewing any C# (.cs) code, and whenever the user asks about C# naming, style review, or "does this follow our coding standards." Apply automatically, without waiting to be asked, any time C# identifiers are created or edited.
---

# Cognine C# Naming Conventions

Source: Cognine C# Coding Standards & Best Practices Guide, AzureApps Practice, v1.0, Section 1.

Apply these rules any time you write, generate, or review C# code. If existing code in the
repository violates a rule, flag it in review rather than silently matching it.

## 1.1 Naming convention reference

| Element | Convention | Example |
|---|---|---|
| Namespace | PascalCase | `MyCompany.OrderManagement.Domain` |
| Class | PascalCase | `CustomerService` |
| Interface | `I` + PascalCase | `ICustomerRepository` |
| Abstract class | PascalCase (no `Base` suffix) | `NotificationSender` |
| Method | PascalCase | `GetCustomerByIdAsync()` |
| Property | PascalCase | `FirstName`, `TotalAmount` |
| Private field | `_camelCase` | `_customerService`, `_logger` |
| Local variable | camelCase | `customerList`, `pageIndex` |
| Parameter | camelCase | `customerId`, `cancellationToken` |
| Constant | PascalCase | `MaxRetryCount`, `DefaultPageSize` |
| Enum type | PascalCase | `OrderStatus` |
| Enum value | PascalCase | `OrderStatus.PendingPayment` |
| Event | PascalCase | `CustomerCreated`, `PaymentFailed` |
| Async method | PascalCase + `Async` suffix | `GetCustomerByIdAsync()` |
| Generic parameter | `T` + PascalCase | `TEntity`, `TResult`, `TKey` |

## 1.2 Correct naming — reference example

```csharp
// CORRECT naming conventions
public interface ICustomerRepository
{
    Task<Customer?> GetByIdAsync(int id, CancellationToken ct = default);
    Task<IReadOnlyList<Customer>> GetActiveAsync(CancellationToken ct = default);
}

public class CustomerRepository : ICustomerRepository
{
    private readonly AppDbContext _db;
    private readonly ILogger<CustomerRepository> _logger;

    private const int MaxPageSize = 100;
}
```

## 1.3 Naming violations — what to avoid

```csharp
// AVOID: these naming violations will fail code review
public class mgr                 // ✗ abbreviation, unclear
{
    private string strName;      // ✗ Hungarian notation
    private int x;                // ✗ meaningless name

    public void DoIt()            // ✗ vague method name
    {
        var data = GetData();     // ✗ async method missing 'Async' suffix
    }
}
```

## 1.4 Additional naming rules

- Do **not** use abbreviations unless universally understood (`Id`, `Url`, `Api`, `Dto` are acceptable).
- Do **not** use Hungarian notation (no `strName`, `intCount`, `bIsActive`).
- Async methods **must** be suffixed with `Async` — enforced by Roslyn analyser `VSTHRD200`.
- Boolean properties should read as questions: `IsActive`, `HasOrders`, `CanDelete`.
- Avoid generic suffixes: `Manager`, `Helper`, `Processor` — prefer descriptive names
  (e.g. `OrderPdfGenerator`, not `OrderHelper`).
- Test class names: `<ClassUnderTest>Tests` (e.g. `CustomerServiceTests`).
- Test method names: `MethodName_StateUnderTest_ExpectedBehaviour`
  (see the `csharp-unit-testing` skill for full detail).

## Quick self-check before finishing any C# edit

1. Every interface starts with `I` and every abstract class has no `Base` suffix.
2. Every async method ends in `Async`.
3. No Hungarian-notation prefixes (`str`, `int`, `b`) anywhere.
4. No bare `Manager`/`Helper`/`Processor` class names — rename to describe the actual
   responsibility (pairs well with the `csharp-architecture-design` skill's Single
   Responsibility rule).
5. Private fields are `_camelCase`; locals and parameters are `camelCase`; everything
   public is `PascalCase`.
6. Test classes/methods follow `<ClassUnderTest>Tests` and
   `MethodName_StateUnderTest_ExpectedBehaviour`.

If you find a violation while reviewing or editing existing code, call it out explicitly and
propose the compliant rename rather than leaving it as-is.
