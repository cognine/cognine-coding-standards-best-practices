---
name: efcore-security-practices
description: Preventing SQL injection in EF Core - why LINQ queries are always safe, why FromSqlInterpolated/ExecuteSqlInterpolatedAsync are safe (interpolation is translated to parameters) while FromSqlRaw with an interpolated string is NOT safe, and why string concatenation is always prohibited. Also covers connection string security via User Secrets (local) and Azure Key Vault + Managed Identity (shared/production). Use this skill whenever writing a raw SQL query, a FromSqlRaw/FromSqlInterpolated call, or configuring a DbContext's connection string. A companion hook scans file writes for these exact mistakes.
---

# EF Core Security Practices

A companion hook (`check_security_practices.py`) scans every `.cs` file write/edit for
hardcoded connection strings and unsafe raw-SQL patterns and blocks the write. This skill is
the guidance that should make the hook rarely have anything to catch.

## Preventing SQL injection

EF Core LINQ queries are **always parameterised** — safe from SQL injection by design. The
risk only appears with raw SQL methods.

```csharp
// CORRECT — LINQ query: always safe, parameterised by EF Core automatically
var result = await _db.Employees
    .Where(e => e.LastName == filter.SearchTerm)
    .ToListAsync(ct);

// CORRECT — FromSqlInterpolated: EF translates {} placeholders to SQL @parameters
var result = await _db.Employees
    .FromSqlInterpolated($"EXEC hr.sp_GetByDept {deptId}, {status}")
    .ToListAsync(ct);
```

**Two things are never acceptable, and one of them is a subtle trap:**

```csharp
// NEVER — string concatenation: classic SQL injection
var sql = "SELECT * FROM hr.Employees WHERE Name = '" + userInput + "'";
// If userInput = "'; DROP TABLE Employees; --" the database is compromised

// NEVER — FromSqlRaw with an interpolated string ($"...") is a DIFFERENT, UNSAFE thing
// from FromSqlInterpolated($"..."). FromSqlRaw does NOT parameterise its input at all —
// passing it a $"..." string just concatenates the values into the SQL text, silently.
var result = _db.Employees.FromSqlRaw($"SELECT * FROM hr.Employees WHERE Name = '{userInput}'");
```

The `FromSqlRaw` + `$"..."` combination is the single most dangerous EF-specific mistake in
this document because it *looks* just as safe as `FromSqlInterpolated` at a glance, but isn't.
If you need explicit parameters with `FromSqlRaw`, pass real `SqlParameter` objects:

```csharp
// CORRECT — raw SQL with explicit parameters
var employees = await _db.Employees
    .FromSqlRaw("EXEC hr.sp_GetEmployees @DeptId, @Status",
        new SqlParameter("@DeptId", deptId),
        new SqlParameter("@Status", status))
    .ToListAsync(ct);
```

The companion hook specifically flags `FromSqlRaw(` / `ExecuteSqlRaw(` / `ExecuteSqlRawAsync(`
calls whose argument is an interpolated (`$"..."`) string, in addition to plain string
concatenation building SQL text.

## Connection string security

Connection strings contain credentials and must never be stored in source code or committed
configuration files.

```csharp
// Local development — User Secrets (stored outside the project, never committed)
// dotnet user-secrets set "ConnectionStrings:HRDatabase" "Server=.;Database=HR_Dev;..."

// Production — Azure Key Vault via Managed Identity
var kvUri = new Uri($"https://{config["KeyVault:Name"]}.vault.azure.net/");
builder.Configuration.AddAzureKeyVault(kvUri, new DefaultAzureCredential());

// Registration reads from config at startup either way
services.AddDbContext<HRDbContext>(opt =>
    opt.UseSqlServer(config.GetConnectionString("HRDatabase"), sql => sql.EnableRetryOnFailure(3)));

// NEVER — hardcoded connection string in any file
// opt.UseSqlServer("Server=prod;Database=HR;Password=MyPassword123");
```

Use **User Secrets** for local development and **Azure Key Vault + Managed Identity** for every
shared/production environment — never a literal connection string with a password in a `.cs`
or checked-in `.json` file, "just for a quick test" included.
