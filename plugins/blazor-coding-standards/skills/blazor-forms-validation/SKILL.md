---
name: blazor-forms-validation
description: Cognine's Blazor forms and validation standards - every form uses EditForm (never a plain HTML form element) with a model, OnValidSubmit and OnInvalidSubmit, DataAnnotationsValidator plus FluentValidationValidator, ValidationMessage per field and ValidationSummary, built-in InputText/InputSelect/InputNumber inputs, a disabled submit button with submitting state, code-behind that maps the ViewModel to a DTO, shows business-rule (DomainException) messages but a generic message for unexpected errors, and custom inputs built by inheriting InputBase (TryParseValueFromString, FormatValueAsString). Use whenever building or reviewing a Blazor form, input component, or submit handler. Complements the component-design hook that blocks plain HTML forms and the security hook that blocks raw exception messages shown to users.
---

# Cognine Blazor — Forms & Validation

Companion hooks: `check_component_design.py` blocks a plain `<form>` element in a `.razor` file;
`check_blazor_security.py` blocks showing `ex.Message` from a generic `catch (Exception ex)`.

## EditForm — the standard form component

**All Blazor forms use `EditForm`, never a plain HTML `<form>`.** `EditForm` integrates with
Blazor validation, provides the `EditContext` the validation components need, and manages
submission state.

```razor
@* Standard form with DataAnnotationsValidator and FluentValidation *@
<EditForm Model="_createViewModel" OnValidSubmit="HandleValidSubmit"
          OnInvalidSubmit="HandleInvalidSubmit">
    <DataAnnotationsValidator />
    <FluentValidationValidator />

    <div class="mb-3">
        <label for="firstName">First Name</label>
        <InputText id="firstName" class="form-control"
                   @bind-Value="_createViewModel.FirstName" />
        @* ValidationMessage renders the error message for this specific field *@
        <ValidationMessage For="@(() => _createViewModel.FirstName)" />
    </div>

    <div class="mb-3">
        <label for="dept">Department</label>
        <InputSelect id="dept" class="form-select"
                     @bind-Value="_createViewModel.DepartmentId">
            <option value="">-- Select Department --</option>
            @foreach (var dept in _departments)
            {
                <option value="@dept.Id">@dept.Name</option>
            }
        </InputSelect>
        <ValidationMessage For="@(() => _createViewModel.DepartmentId)" />
    </div>

    <div class="mb-3">
        <label for="salary">Salary</label>
        @* InputNumber handles numeric conversion and prevents non-numeric input *@
        <InputNumber id="salary" class="form-control"
                     @bind-Value="_createViewModel.Salary" />
        <ValidationMessage For="@(() => _createViewModel.Salary)" />
    </div>

    @* ValidationSummary shows all validation errors in one place *@
    <ValidationSummary />

    @if (_serverError is not null)
    {
        <div class="alert alert-danger">@_serverError</div>
    }

    <button type="submit" class="btn btn-primary" disabled="@_isSubmitting">
        @(_isSubmitting ? "Saving..." : "Save Employee")
    </button>
</EditForm>
```

Rules:
- One `ValidationMessage` per input; a `ValidationSummary` for the form.
- Use the built-in inputs (`InputText`, `InputTextArea`, `InputNumber`, `InputSelect`,
  `InputDate`, `InputCheckbox`) so binding and validation state work.
- Disable the submit button while submitting to prevent double submission.
- `FluentValidationValidator` comes from `Blazored.FluentValidation` (see
  `blazor-approved-libraries`).
- Bind to a **ViewModel**, not a domain entity or the API DTO directly; map on submit.
- Client-side validation is **UI convenience only** — the server/API validates again (see
  `blazor-security-practices`).
- In a .NET 8+ Blazor Web App using static server rendering, give the `EditForm` a unique
  `FormName` and bind the model with `[SupplyParameterFromForm]`.

## Code-behind for forms

```csharp
// EmployeeCreate.razor.cs
public partial class EmployeeCreate
{
    [Inject] private IEmployeeService EmployeeService { get; set; } = default!;
    [Inject] private NavigationManager Navigation       { get; set; } = default!;
    [Inject] private IMapper Mapper                     { get; set; } = default!;
    [Inject] private ILogger<EmployeeCreate> Logger    { get; set; } = default!;

    private EmployeeCreateViewModel _createViewModel = new();
    private IList<DepartmentDto>    _departments      = [];
    private bool                    _isSubmitting;
    private string?                 _serverError;

    protected override async Task OnInitializedAsync()
        => _departments = await EmployeeService.GetDepartmentsAsync();

    private async Task HandleValidSubmit()
    {
        _isSubmitting = true;
        _serverError  = null;
        try
        {
            var dto = Mapper.Map<EmployeeCreateDto>(_createViewModel);
            await EmployeeService.CreateAsync(dto);
            Navigation.NavigateTo("/employees");
        }
        catch (DomainException ex)
        {
            // Business rule violation — show the message to the user
            _serverError = ex.Message;
        }
        catch (Exception ex)
        {
            Logger.LogError(ex, "Unexpected error creating employee");
            _serverError = "An unexpected error occurred. Please try again.";
        }
        finally { _isSubmitting = false; }
    }

    private void HandleInvalidSubmit()
        // Validation failed — EditForm already shows ValidationMessage components.
        // Nothing to do here unless you need custom analytics or logging.
        => Logger.LogDebug("Form submitted with validation errors");
}
```

- Only **known business-rule exceptions** (`DomainException`) show their message. Unexpected
  exceptions are logged and the user sees a **generic** message (🚫 the security hook blocks
  `ex.Message` from `catch (Exception ex)` reaching the UI).

## Custom input components

When the built-in inputs don't fit, **inherit from `InputBase<TValue>`** — it integrates with
`EditForm`, `EditContext` and `ValidationMessage` without extra wiring.

```csharp
// A custom currency input that formats the value with a currency symbol
public class CurrencyInput : InputBase<decimal>
{
    // Override TryParseValueFromString to convert the raw string to the model type
    protected override bool TryParseValueFromString(
        string? value,
        out decimal result,
        out string validationErrorMessage)
    {
        // Strip currency symbol and thousands separators before parsing
        var cleaned = value?.Replace("£", "").Replace(",", "").Trim();

        if (decimal.TryParse(cleaned, out result))
        {
            validationErrorMessage = string.Empty;
            return true;
        }

        validationErrorMessage = "Please enter a valid amount (e.g. 25,000.00)";
        result = default;
        return false;
    }

    // Override FormatValueAsString to control how the decimal displays in the input
    protected override string? FormatValueAsString(decimal value)
        => value == 0 ? null : value.ToString("N2");

    // Render the input element bound to CurrentValueAsString
    protected override void BuildRenderTree(RenderTreeBuilder builder)
    {
        builder.OpenElement(0, "input");
        builder.AddMultipleAttributes(1, AdditionalAttributes);
        builder.AddAttribute(2, "class", CssClass);
        builder.AddAttribute(3, "value", CurrentValueAsString);
        builder.AddAttribute(4, "onchange",
            EventCallback.Factory.CreateBinder<string?>(this, v => CurrentValueAsString = v, CurrentValueAsString));
        builder.CloseElement();
    }
}
```

```razor
@* Usage in a form *@
<CurrencyInput @bind-Value="_model.Salary" class="form-control" />
<ValidationMessage For="@(() => _model.Salary)" />
```

(A `.razor` component inheriting `InputBase<T>` via `@inherits InputBase<decimal>` with an
`<input>` in markup is equally acceptable.)

## Review checklist

- [ ] `EditForm` with validators, per-field `ValidationMessage`, and `ValidationSummary`.
- [ ] Submit disabled while submitting; ViewModel mapped to a DTO.
- [ ] Only `DomainException` messages shown; unexpected errors logged + generic message.
- [ ] Custom inputs inherit `InputBase<T>`.
