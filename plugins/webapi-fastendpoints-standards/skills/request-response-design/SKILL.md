---
name: request-response-design
description: Use when designing API response shapes, error handling, pagination, or hypermedia links for a Web API or FastEndpoints project - covers the standard response envelope, RFC 7807 ProblemDetails, and HATEOAS links.
---

# Request & Response Design

## Standardised response envelope

Successful responses (where the project uses an explicit envelope rather
than returning the resource directly) follow a consistent shape so clients
always know where to find data, errors, and a correlation id:

```csharp
public class ApiResponse<T>
{
    public bool Success { get; init; }
    public T? Data { get; init; }
    public string? Message { get; init; }
    public string CorrelationId { get; init; } = string.Empty;
    public IEnumerable<ApiError> Errors { get; init; } = [];
}
public record ApiError(string Field, string Message);
```

Paginated collections use a dedicated shape with page metadata and,
optionally, HATEOAS next/previous links:

```csharp
public class PagedResponse<T>
{
    public IEnumerable<T> Data { get; init; } = [];
    public int TotalCount { get; init; }
    public int Page { get; init; }
    public int PageSize { get; init; }
    public int TotalPages => (int)Math.Ceiling((double)TotalCount / PageSize);
    public bool HasNextPage => Page < TotalPages;
    public bool HasPreviousPage => Page > 1;
    public string? NextPageUrl { get; init; }
    public string? PreviousPageUrl { get; init; }
}
```

## Error responses — RFC 7807 ProblemDetails

All error responses use `application/problem+json` (RFC 7807), produced
centrally by exception-handling middleware rather than ad hoc per
controller/endpoint:

```csharp
var problem = new ProblemDetails
{
    Title = title,
    Status = status,
    Detail = status < 500 ? ex.Message : null,   // never leak internals on 5xx
    Instance = ctx.Request.Path
};
problem.Extensions["correlationId"] = ctx.TraceIdentifier;
problem.Extensions["timestamp"] = DateTime.UtcNow;
```

Map domain/application exceptions to status codes centrally:

| Exception | Status |
|---|---|
| `NotFoundException` | 404 |
| `DomainException` | 409 |
| `ValidationException` | 422 |
| `UnauthorizedAccessException` | 401 |
| `ForbiddenAccessException` | 403 |
| (anything else) | 500, with `Detail` suppressed |

Validation failures use `ValidationProblemDetails` with a per-field
`errors` dictionary rather than a flat message string.

## HATEOAS

Where a resource response benefits from discoverability (collection or
single-resource endpoints with related operations), include a `Links`
collection so clients can follow relations instead of hardcoding URLs:

```csharp
public record Link(string Href, string Rel, string Method);
```

Not every endpoint needs this — apply it to the resources most commonly
navigated from (e.g. an employee resource linking to `self`, `update`,
`delete`, and its `leave-requests` sub-resource).

## Review checklist

- Do error paths return `ProblemDetails`/`ValidationProblemDetails`
  consistently, never a bespoke error shape?
- Is `Detail` ever populated for a 5xx response? (It shouldn't be —
  that risks leaking internals.)
- Do paginated list responses expose `TotalCount`/`Page`/`PageSize` and
  derive `TotalPages`/`HasNextPage` rather than requiring the client to
  compute them?
