---
name: testing-conventions
description: Use when writing or reviewing unit tests, integration tests, or architecture tests for a Web API or FastEndpoints project, or evaluating whether test coverage is sufficient before a PR.
---

# Unit Testing Conventions

## Testing strategy

| Test type | What it tests | Framework | Target speed |
|---|---|---|---|
| Unit | Service layer, validators, domain logic, mapping profiles | xUnit + Moq + FluentAssertions | < 5s |
| Integration | Full HTTP pipeline — routing, auth, filters, middleware, response shape | xUnit + `WebApplicationFactory` | < 60s |
| Architecture | Layer dependency rules — no inner layer referencing an outer one | NetArchTest.Rules | < 5s |
| Contract | API response JSON shapes match the published OpenAPI spec | xUnit + `WebApplicationFactory` + JSON assertions | < 60s |

## Service layer unit tests

Mock all dependencies (repository, unit of work, mapper, current-user
service); name tests `MethodName_Scenario_ExpectedResult`; assert both
the return value and that side effects happened (or didn't):

```csharp
[TestMethod]
public async Task CreateAsync_DuplicateEmail_ThrowsDomainException()
{
    _repoMock.Setup(r => r.ExistsAsync("dup@co.com", default)).ReturnsAsync(true);

    await FluentActions
        .Invoking(() => _sut.CreateAsync(new CreateEmployeeDto { Email = "dup@co.com" }))
        .Should().ThrowAsync<DomainException>()
        .WithMessage("*already registered*");

    _uowMock.Verify(u => u.SaveChangesAsync(default), Times.Never);
}
```

That last `Verify(..., Times.Never)` matters as much as the exception
assertion — it confirms the failed operation didn't have a side effect.

## Integration tests via WebApplicationFactory

Exercise the real pipeline in memory, including auth, so tests catch what
unit tests can't: wrong status codes, missing `[Authorize]`, wrong content
type, wrong JSON shape.

```csharp
public class CustomWebApplicationFactory<TProgram> : WebApplicationFactory<TProgram> where TProgram : class
{
    protected override void ConfigureWebHost(IWebHostBuilder builder)
        => builder.ConfigureTestServices(services =>
        {
            services.RemoveAll<DbContextOptions<HRDbContext>>();
            services.AddDbContext<HRDbContext>(opt => opt.UseInMemoryDatabase(Guid.NewGuid().ToString()));
            services.RemoveAll<IConnectionMultiplexer>();
            services.AddDistributedMemoryCache();
        });
}
```

Cover at minimum: an authenticated happy path (200 + correct shape), an
unauthenticated request (401), and an invalid-input request (422 with
field-level errors) for every endpoint.

## Coverage requirements

| Layer | Minimum coverage |
|---|---|
| Application / Service layer | 85% — every business rule needs a test |
| Domain (entities, value objects) | 90% — pure C#, should be thorough |
| Infrastructure / Repositories | 65% — integration tests via Testcontainers supplement |
| API Controllers / Endpoints | 60% — integration tests via `WebApplicationFactory` supplement |

Before treating a change as done, check whether the layer(s) touched are
at or above their target — and remember from `git-workflow` that a PR
can't merge if coverage drops below the project baseline, even if these
per-layer targets are individually met.

## Review checklist

- Does every new business rule have a Layer-appropriate unit test (see
  `validation-strategy`), not just an integration test that happens to
  exercise it indirectly?
- Do integration tests cover the unauthenticated and invalid-input cases,
  not only the happy path?
- Is a database/cache dependency actually swapped for an in-memory/test
  double in `WebApplicationFactory` setup, rather than hitting a real
  external service?
