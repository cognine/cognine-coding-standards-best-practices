---
name: csharp-unit-testing
description: Cognine's C# unit testing conventions - test method naming (MethodName_StateUnderTest_ExpectedBehaviour), the Arrange-Act-Assert pattern with xUnit/Moq/FluentAssertions/Bogus, minimum coverage requirements per architectural layer, and integration testing with Testcontainers. Use this skill whenever writing, generating, or reviewing C# unit or integration tests, or when the user asks about test coverage or test naming.
---

# Cognine C# Unit Testing Conventions

Source: Cognine C# Coding Standards & Best Practices Guide, AzureApps Practice, v1.0, Section 7.

## 7.1 Test method naming

All test methods follow: `MethodName_StateUnderTest_ExpectedBehaviour`.

```
GetByIdAsync_WithValidId_ReturnsMatchingCustomer
GetByIdAsync_WithNonExistentId_ReturnsNull
CreateAsync_WithDuplicateEmail_ThrowsDomainException
ProcessOrder_WhenPaymentServiceDown_PublishesOrderFailedEvent
ValidateAsync_WithInvalidEmail_ReturnsValidationError
```

Never use non-descriptive names like `Test1()`, `CustomerTest()`, `TestCreateCustomer()` — they
fail code review. Test classes are named `<ClassUnderTest>Tests` (see
`csharp-naming-conventions`).

## 7.2 Arrange-Act-Assert pattern

Every unit test has three clearly separated, commented sections. Use **xUnit** `[Fact]`
(or `[Theory]`), **Moq** for mocking dependencies, **FluentAssertions** for assertions, and
**Bogus** (`Faker<T>`) for generating realistic test data — see the `csharp-approved-libraries`
skill for the full approved test-tooling list.

```csharp
public class CustomerServiceTests
{
    private readonly Mock<ICustomerRepository> _repoMock = new();
    private readonly Mock<IEmailService> _emailMock = new();
    private readonly CustomerService _sut;

    public CustomerServiceTests()
        => _sut = new CustomerService(_repoMock.Object, _emailMock.Object);

    [Fact]
    public async Task CreateAsync_WithValidRequest_ReturnsNewCustomer()
    {
        // Arrange
        var request = new Faker<CreateCustomerRequest>()
            .RuleFor(r => r.Email, f => f.Internet.Email())
            .RuleFor(r => r.FirstName, f => f.Name.FirstName())
            .Generate();
        _repoMock.Setup(r => r.AddAsync(It.IsAny<Customer>(), default))
            .Returns(Task.CompletedTask);

        // Act
        var result = await _sut.CreateAsync(request);

        // Assert
        result.Should().NotBeNull();
        result.Email.Should().Be(request.Email);
        _emailMock.Verify(e => e.SendWelcomeAsync(result), Times.Once);
    }
}
```

The system under test is conventionally named `_sut`. Keep exactly one behaviour per test —
if you find yourself asserting several unrelated outcomes, split into separate `[Fact]`s.

## 7.3 Test Explorer — passing suite

Every test you write or modify must actually run and pass before you consider the task done —
don't leave a red/failing test in the suite. Integration tests should live in a separate
folder (`MyApp.Tests/Integration/`) and are typically excluded from the fast local unit-test
run (see the folder structure in `csharp-folder-structure`).

## 7.4 Coverage requirements

| Layer | Minimum coverage | Test type |
|---|---|---|
| Domain (entities, value objects) | 90% | Unit |
| Application (services, handlers) | 80% | Unit |
| Infrastructure (repositories) | 70% | Integration |
| API (controllers/endpoints) | 60% | Integration |

When adding new Domain or Application code, write the accompanying unit tests in the same
change — don't defer them. A pull request that drops coverage below these thresholds should
not be considered complete (this is also enforced by the CI coverage gate — see the
`branching-and-security` hook's CI reference and Section 6.4/8.5 of the standards).

## 7.5 Integration testing with Testcontainers

Infrastructure-layer (repository) tests that touch EF Core should spin up a **real** SQL
Server via **Testcontainers**, not an in-memory provider, because in-memory providers don't
catch real SQL Server behaviour differences.

```csharp
public class CustomerRepositoryTests : IAsyncLifetime
{
    private readonly MsSqlContainer _sqlContainer = new MsSqlBuilder().Build();
    private AppDbContext _ctx = null!;

    public async Task InitializeAsync()
    {
        await _sqlContainer.StartAsync();
        var options = new DbContextOptionsBuilder<AppDbContext>()
            .UseSqlServer(_sqlContainer.GetConnectionString()).Options;
        _ctx = new AppDbContext(options);
        await _ctx.Database.MigrateAsync();
    }

    [Fact]
    public async Task AddAsync_ThenGetById_ReturnsPersisted()
    {
        var customer = new Faker<Customer>()
            .RuleFor(c => c.Email, f => f.Internet.Email()).Generate();
        var repo = new CustomerRepository(_ctx);
        await repo.AddAsync(customer);
        await _ctx.SaveChangesAsync();

        var found = await repo.GetByIdAsync(customer.Id);
        found.Should().BeEquivalentTo(customer);
    }

    public async Task DisposeAsync() => await _sqlContainer.DisposeAsync();
}
```

## Self-check before finishing a test file

1. Test method names follow `MethodName_StateUnderTest_ExpectedBehaviour`.
2. Arrange/Act/Assert are visually separated (blank line + comment).
3. Mocks use Moq (`Mock<T>`), assertions use FluentAssertions (`.Should()`), test data uses
   Bogus (`Faker<T>`) where realistic data helps.
4. Repository/EF integration tests use `Testcontainers`, not an in-memory EF provider.
5. New Domain/Application code has tests meeting the coverage table above.
