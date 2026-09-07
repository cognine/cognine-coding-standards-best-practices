---
name: csharp-comments-documentation
description: Cognine's C# commenting and XML documentation standards - required XML doc comments on every public member, and rules for inline comments (why not what, ticket references, no commented-out code, TODO/FIXME format). Use this skill whenever writing or reviewing any public class, interface, method, or property in C#, or whenever adding inline comments, TODOs, or FIXMEs to C# code.
---

# Cognine C# Commenting & Documentation Standards

Source: Cognine C# Coding Standards & Best Practices Guide, AzureApps Practice, v1.0, Section 2.

## 2.1 XML documentation comments

Every **public** class, interface, method, and property requires XML documentation comments.
These feed Swagger/OpenAPI generation and IDE tooltips, so they must be complete and accurate,
not boilerplate.

Required tags for a public method: `<summary>`, `<param>` for every parameter,
`<returns>` (if non-void), and `<exception>` for every exception type it can throw.

```csharp
/// <summary>
/// Processes a customer order and initiates the payment workflow.
/// Throws <see cref="OrderNotFoundException"/> if the order does not exist.
/// </summary>
/// <param name="orderId">The unique identifier of the order to process.</param>
/// <param name="ct">Cancellation token for the async operation.</param>
/// <returns>
/// A <see cref="ProcessOrderResult"/> containing payment confirmation details.
/// </returns>
/// <exception cref="OrderNotFoundException">
/// Thrown when <paramref name="orderId"/> does not match any persisted order.
/// </exception>
[Authorize]
public async Task<ProcessOrderResult> ProcessOrderAsync(int orderId, CancellationToken ct)
```

When you generate a new public class/interface/method/property, generate the XML doc comment
in the same edit — do not leave it for a follow-up pass, and do not write a `<summary>` that
merely restates the member name (e.g. `/// <summary>Gets the customer.</summary>` on
`GetCustomer()` is not acceptable if there's any nontrivial behaviour to describe).

## 2.2 Inline comments — rules

- **Comment WHY, not WHAT.** The code already shows what it does; a comment should explain
  business reasoning, an SLA, a workaround, or a non-obvious constraint.
- **Reference ticket IDs for non-obvious decisions**: `// [PROJ-123]: Retry 3x — provider SLO`.
- **Never commit commented-out code** — rely on version control history instead of leaving
  dead code behind a `//`.
- **`TODO`/`FIXME` must include a ticket reference**: `// TODO [PROJ-456]: Switch to Redis`.
  A bare `// TODO` or `// FIXME` with no ticket is not acceptable.

```csharp
// Good — explains intent, not mechanics
// Retry up to 3 times — payment provider returns 503 during nightly batch windows
// See PROJ-1423 for the original investigation and provider's recommendation
var policy = Policy.Handle<HttpRequestException>().RetryAsync(3);

// Bad — just restates the code
// Get customer by id
var customer = await _repo.GetByIdAsync(id);

// Increment i
i++;
```

## Self-check before finishing an edit

1. Every newly added/changed public class, interface, method, or property has a complete
   XML doc comment (`<summary>`, `<param>`, `<returns>`, `<exception>` as applicable).
2. No inline comment merely paraphrases the line below it — delete or rewrite those.
3. No commented-out code blocks were introduced.
4. Any `TODO`/`FIXME` carries a ticket reference.
