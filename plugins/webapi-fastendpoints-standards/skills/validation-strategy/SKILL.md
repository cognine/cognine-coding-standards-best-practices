---
name: validation-strategy
description: Use when adding or reviewing input validation for a request DTO, application DTO, or domain operation in a Web API or FastEndpoints project - deciding which of the three validation layers a given rule belongs in.
---

# Three-Layer Validation Strategy

Validation applies at three distinct layers. No single layer should be
relied on alone — defence in depth means each layer catches a different
class of problem, and skipping straight to layer 3 (or only doing layer 1)
leaves gaps.

| Layer | Catches | Runs |
|---|---|---|
| 1 — Data annotations | Structural issues: missing fields, wrong format, length violations | Controller `ModelState` / FastEndpoints auto-validation, before the action/handler runs |
| 2 — FluentValidation | Business-rule validation: value ranges, cross-field rules, conditional requirements | Application layer, before service logic executes |
| 3 — Service/Domain | Business invariants: uniqueness, entity-state rules | Application service or domain entity constructor/method |

## Layer 1 — structural, on the request DTO

```csharp
public class CreateEmployeeRequest
{
    [Required, MaxLength(100)]
    public string FirstName { get; init; } = string.Empty;

    [Required, EmailAddress, MaxLength(254)]
    public string Email { get; init; } = string.Empty;
}
```

## Layer 2 — business rules, on the Application DTO

```csharp
public class CreateEmployeeDtoValidator : AbstractValidator<CreateEmployeeDto>
{
    public CreateEmployeeDtoValidator()
    {
        RuleFor(x => x.Salary).GreaterThan(0).LessThanOrEqualTo(500_000);

        // Cross-field rule
        RuleFor(x => x.ProbationMonths)
            .LessThan(x => x.ContractMonths)
            .When(x => x.ContractMonths.HasValue);
    }
}
```

## Layer 3 — invariants that need external state (a database lookup, another
aggregate), enforced in the service:

```csharp
public async Task<EmployeeDto> CreateAsync(CreateEmployeeDto dto, CancellationToken ct)
{
    if (await _repo.ExistsAsync(dto.Email, ct))
        throw new DomainException($"An employee with email '{dto.Email}' is already registered.");

    var dept = await _deptRepo.GetByIdAsync(dto.DepartmentId, ct)
        ?? throw new NotFoundException($"Department {dto.DepartmentId} not found.");

    if (!dept.IsAcceptingNewEmployees)
        throw new DomainException($"Department '{dept.Name}' is not currently accepting new employees.");
}
```

## Deciding which layer a new rule belongs in

- Can this be checked from the shape of the request alone (required,
  length, format)? → Layer 1.
- Does it need only the values already on the DTO (ranges, cross-field
  comparisons)? → Layer 2.
- Does it need a database lookup, another service, or knowledge of
  existing records? → Layer 3, and it should raise a domain-specific
  exception (`DomainException`, `NotFoundException`), not a generic one.

## Review checklist

- Is a business invariant (e.g. uniqueness) being checked only in a
  FluentValidation rule instead of the service layer, where it's
  vulnerable to races and can't see the full picture? Move it to Layer 3.
- Is a purely structural check (e.g. `[Required]`) being duplicated as a
  FluentValidation rule for no reason? Prefer Layer 1 for structural
  concerns to avoid redundant validation code.
