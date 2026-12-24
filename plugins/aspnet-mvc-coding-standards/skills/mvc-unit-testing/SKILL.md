---
name: mvc-unit-testing
description: Cognine's ASP.NET Core MVC testing conventions - three test categories (Unit for services/domain/validators/AutoMapper profiles with xUnit or MSTest + Moq + FluentAssertions under 5s; Integration for controllers, EF repositories and the full HTTP pipeline with WebApplicationFactory + Testcontainers under 60s; Architecture tests for layer dependency rules with NetArchTest.Rules), Arrange-Act-Assert, MethodName_Scenario_ExpectedResult naming, mocking repositories/IUnitOfWork/IMapper/ICurrentUserService with a _sut, and per-layer coverage minimums (Application 85%, Domain 90%, Infrastructure 65%, Web 50%). Use this skill whenever writing, generating, or reviewing tests for an MVC solution, adding a feature or bugfix that needs tests, or setting coverage gates.
---

# Cognine ASP.NET Core MVC — Unit Testing Conventions

Because all business logic lives in Application and depends only on interfaces, every service
method can be tested with mocks — no database, web server, or external dependency.

## Testing strategy

| Test type | What to test | Framework | Target speed |
|---|---|---|---|
| **Unit** | Service layer, domain logic, validators, AutoMapper profiles | xUnit **or** MSTest + Moq + FluentAssertions | < 5 s total |
| **Integration** | Controllers end-to-end, EF Core repositories, full HTTP pipeline | xUnit + WebApplicationFactory + Testcontainers | < 60 s |
| **Architecture** | Layer dependency rules — no outer layer referenced by an inner one | NetArchTest.Rules | < 5 s |

Pick one unit framework per solution (xUnit or MSTest) and stay consistent. Suggested layout
in `MyCompany.HR.Tests/`: `Unit/Services`, `Unit/Domain`, `Unit/Validators`, `Unit/Mappings`,
`Integration/Controllers`, `Integration/Repositories`, `Architecture/`.

## Unit testing the service layer

- **Arrange / Act / Assert** — three clearly separated, commented phases.
- One scenario per test method.
- Name: **`MethodName_Scenario_ExpectedResult`**, e.g.
  `CreateAsync_DuplicateEmail_ThrowsDomainException`.
- The object under test is `_sut`; dependencies are `Mock<T>` fields; loggers use
  `NullLogger<T>.Instance`.
- Verify interactions that matter (`Times.Once` / `Times.Never` on `SaveChangesAsync`).

```csharp
// Tests/Unit/Services/EmployeeServiceTests.cs
[TestClass]
public class EmployeeServiceTests
{
    // Mocks replace real implementations — no database or HTTP required
    private readonly Mock<IEmployeeRepository> _repoMock   = new();
    private readonly Mock<IUnitOfWork>         _uowMock    = new();
    private readonly Mock<IMapper>             _mapperMock = new();
    private readonly Mock<ICurrentUserService> _userMock   = new();
    private readonly EmployeeService           _sut;  // System Under Test

    public EmployeeServiceTests()
        => _sut = new EmployeeService(
               _repoMock.Object, _uowMock.Object,
               _mapperMock.Object, _userMock.Object,
               NullLogger<EmployeeService>.Instance);

    [TestMethod]
    public async Task CreateAsync_NewUniqueEmail_CreatesAndReturnsDto()
    {
        // Arrange — define inputs and mock behaviours
        var dto      = new EmployeeCreateDto { FirstName = "Jane", Email = "j@co.com" };
        var entity   = new Employee { EmployeeId = 1 };
        var expected = new EmployeeDto { EmployeeId = 1, FirstName = "Jane" };

        _repoMock.Setup(r => r.ExistsAsync("j@co.com", default)).ReturnsAsync(false);
        _mapperMock.Setup(m => m.Map<Employee>(dto)).Returns(entity);
        _mapperMock.Setup(m => m.Map<EmployeeDto>(entity)).Returns(expected);

        // Act — call the method under test
        var result = await _sut.CreateAsync(dto);

        // Assert — verify the outcome and interactions
        result.Should().BeEquivalentTo(expected);
        _repoMock.Verify(r => r.AddAsync(entity, default), Times.Once);
        _uowMock.Verify(u => u.SaveChangesAsync(default), Times.Once);
    }

    [TestMethod]
    public async Task CreateAsync_DuplicateEmail_ThrowsDomainException()
    {
        // Arrange — set up the scenario where the email is already registered
        var dto = new EmployeeCreateDto { Email = "existing@co.com" };
        _repoMock.Setup(r => r.ExistsAsync("existing@co.com", default))
                 .ReturnsAsync(true);

        // Act + Assert — verify exception is thrown and SaveChanges is never called
        await FluentActions
            .Invoking(() => _sut.CreateAsync(dto))
            .Should().ThrowAsync<DomainException>()
            .WithMessage("*already exists*");

        _uowMock.Verify(u => u.SaveChangesAsync(default), Times.Never);
    }
}
```

For every service method, cover at minimum: the happy path, each business-rule rejection,
and not-found. **Every business rule must have a test.**

## Integration tests with WebApplicationFactory

Spin up the real pipeline (middleware, filters, routing) in memory with test substitutions;
use Testcontainers for real SQL Server behaviour. The Web project needs
`public partial class Program { }` so `WebApplicationFactory<Program>` can see it.

```csharp
// Tests/Integration/EmployeeControllerTests.cs
public class EmployeeControllerTests
    : IClassFixture<CustomWebApplicationFactory<Program>>
{
    private readonly HttpClient _client;

    public EmployeeControllerTests(CustomWebApplicationFactory<Program> factory)
        => _client = factory.CreateClient();

    [Fact]
    public async Task Index_AuthenticatedUser_Returns200WithEmployeeList()
    {
        // Include a valid Bearer token (or cookie) to pass authentication
        _client.DefaultRequestHeaders.Authorization =
            new AuthenticationHeaderValue("Bearer", TestJwtHelper.CreateToken());

        var response = await _client.GetAsync("/Employees");

        response.StatusCode.Should().Be(HttpStatusCode.OK);
    }

    [Fact]
    public async Task Create_InvalidViewModel_Returns422WithValidationErrors()
    {
        // Submit a form with a missing required field to test validation pipeline
        var form = new FormUrlEncodedContent(new[]
        {
            new KeyValuePair<string, string>("FirstName", ""),  // Empty — invalid
            new KeyValuePair<string, string>("Email",     "valid@test.com"),
        });

        var response = await _client.PostAsync("/Employees/Create", form);
        response.StatusCode.Should().Be(HttpStatusCode.UnprocessableEntity);
    }
}
```

Note: POSTs in integration tests must account for antiforgery — either fetch the token from
the GET form first, or configure the test factory's antiforgery handling explicitly. Never
remove `[ValidateAntiForgeryToken]` from production code to make a test pass.

## Architecture tests (NetArchTest.Rules)

Encode the layer dependency table from `mvc-project-structure` so it can never silently regress:

```csharp
[Fact]
public void Domain_ShouldNotDependOn_AnyOtherLayerOrFramework()
{
    var result = Types.InAssembly(typeof(Employee).Assembly)
        .ShouldNot().HaveDependencyOnAny(
            "MyCompany.HR.Application", "MyCompany.HR.Infrastructure",
            "MyCompany.HR.Web", "Microsoft.EntityFrameworkCore", "Microsoft.AspNetCore")
        .GetResult();

    result.IsSuccessful.Should().BeTrue();
}

[Fact]
public void Controllers_ShouldNotDependOn_Infrastructure()
{
    var result = Types.InAssembly(typeof(Program).Assembly)
        .That().ResideInNamespace("MyCompany.HR.Web.Controllers")
        .ShouldNot().HaveDependencyOn("MyCompany.HR.Infrastructure")
        .GetResult();

    result.IsSuccessful.Should().BeTrue();
}
```

Add equivalents for "Application must not depend on Infrastructure/Web/EF Core".

## Coverage requirements (floors, not goals)

| Layer | Minimum | Notes |
|---|---|---|
| Application / Service layer | **85%** | Core business logic — every business rule must have a test |
| Domain (Entities, Value Objects) | **90%** | Pure logic, no dependencies |
| Infrastructure / Repositories | **65%** | Via Testcontainers integration tests |
| Web / Controllers | **50%** | Via WebApplicationFactory integration tests |

Meaningful coverage over line-counting: 75% that rigorously tests every rule beats 95% of
happy paths. Coverage is enforced by Coverlet thresholds in CI; a PR must not drop below the
project baseline. Bug fixes **must** include a regression test that fails before the fix.
