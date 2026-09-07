---
name: efcore-testing
description: When to mock IRepository with Moq vs. testing the repository implementation itself with the EF Core InMemory provider (one unique in-memory database per test method), and when to use Testcontainers for integration tests that need real SQL Server behaviour (collation, computed columns, triggers, decimal rounding, stored procedures). Use this skill whenever writing a unit or integration test for a repository, DbContext, or any EF Core query.
---

# EF Core Unit Testing Conventions

## Unit tests — In-Memory provider

For unit-testing **service classes** that depend on a repository, mock the `IRepository`
interface with Moq — no database needed at all. For testing the **repository implementation
itself**, use the EF Core InMemory provider. Give each test method its own uniquely-named
in-memory database so state never leaks between tests.

```csharp
[TestClass]
public class EmployeeRepositoryTests
{
    // Unique database name per test — no shared state, no test interference
    private HRDbContext CreateContext(string? dbName = null)
    {
        var options = new DbContextOptionsBuilder<HRDbContext>()
            .UseInMemoryDatabase(dbName ?? Guid.NewGuid().ToString())
            .Options;
        return new HRDbContext(options);
    }

    [TestMethod]
    public async Task GetPagedAsync_FilterByDepartment_ReturnsOnlyMatchingEmployees()
    {
        // Arrange — seed test data
        await using var ctx = CreateContext();
        ctx.Employees.AddRange(
            new Employee { EmployeeId = 1, LastName = "Smith", DepartmentId = 5, IsActive = true },
            new Employee { EmployeeId = 2, LastName = "Jones", DepartmentId = 5, IsActive = true },
            new Employee { EmployeeId = 3, LastName = "Brown", DepartmentId = 9, IsActive = true }
        );
        await ctx.SaveChangesAsync();
        var repo = new EmployeeRepository(ctx);

        // Act
        var (items, total) = await repo.GetPagedAsync(
            filter: new EmployeeFilterDto { DepartmentId = 5 }, page: 1, size: 25, ct: default);

        // Assert
        total.Should().Be(2);
        items.Should().OnlyContain(e => e.DepartmentId == 5);
        items.Select(e => e.LastName).Should().BeEquivalentTo(["Jones", "Smith"]);
    }
}
```

Never reuse the same in-memory database name across test methods (or omit the name entirely
with a shared default) — that's the single most common cause of flaky, order-dependent tests
in this pattern.

## Integration tests — Testcontainers

The InMemory provider does **not** faithfully replicate SQL Server-specific behaviour: string
collation, computed columns, triggers, decimal rounding, or stored procedure calls. When a test
needs to verify any of those, spin up a real SQL Server via **Testcontainers** instead.

```csharp
// Docker Desktop must be running for Testcontainers to work.
[TestClass]
public class EmployeeRepositoryIntegrationTests : IAsyncLifetime
{
    private readonly MsSqlContainer _db = new MsSqlBuilder().Build();

    public async Task InitializeAsync() => await _db.StartAsync();
    public async Task DisposeAsync() => await _db.DisposeAsync();

    private HRDbContext CreateContext()
    {
        var options = new DbContextOptionsBuilder<HRDbContext>()
            .UseSqlServer(_db.GetConnectionString())
            .Options;
        var ctx = new HRDbContext(options);
        ctx.Database.Migrate();   // Apply all EF Core migrations to the real test database
        return ctx;
    }
}
```

Use **Respawn** (see `efcore-approved-libraries`) to reset the Testcontainers database between
tests instead of tearing down and recreating the whole container each time — much faster for a
larger integration suite.

## Choosing which to write

- Testing business logic in a service that *uses* a repository → mock the repository with Moq.
- Testing that a repository's LINQ query returns the right shape/filtering → EF Core InMemory.
- Testing SQL-Server-specific behaviour (collation, triggers, computed columns, stored
  procedures, decimal precision at the database level) → Testcontainers.MsSql.
