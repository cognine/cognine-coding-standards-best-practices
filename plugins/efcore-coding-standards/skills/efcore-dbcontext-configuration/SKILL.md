---
name: efcore-dbcontext-configuration
description: How to set up a DbContext correctly (one per bounded context, Scoped lifetime, ApplyConfigurationsFromAssembly, global query filters, audit-field interception) and the mandatory rule to configure entities with Fluent API via IEntityTypeConfiguration classes instead of data annotations. Use this skill whenever creating or editing a DbContext class, an entity class, or an IEntityTypeConfiguration class. A companion hook hard-blocks EF-only data annotations (Key, Column, ForeignKey, Table, DatabaseGenerated, etc.) found outside a configuration class.
---

# EF Core DbContext & Entity Configuration

## DbContext setup

There is **one `DbContext` per bounded context** — not one per entity, and not a single global
`DbContext` for the whole application. Register it as **Scoped** in DI (one instance per HTTP
request); every repository operating within a request shares that instance and therefore
shares a transaction boundary.

```csharp
// Infrastructure/Persistence/HRDbContext.cs
public class HRDbContext : DbContext
{
    public HRDbContext(DbContextOptions<HRDbContext> options) : base(options) { }

    public DbSet<Employee> Employees { get; set; }
    public DbSet<Department> Departments { get; set; }
    public DbSet<LeaveRequest> LeaveRequests { get; set; }

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        base.OnModelCreating(modelBuilder);

        // Discovers all IEntityTypeConfiguration<T> classes in this assembly automatically.
        // This keeps OnModelCreating short and clean — never add Fluent API config here.
        modelBuilder.ApplyConfigurationsFromAssembly(typeof(HRDbContext).Assembly);

        // Global query filter: automatically excludes soft-deleted records from every
        // LINQ query on Employee. Use .IgnoreQueryFilters() to bypass when needed.
        modelBuilder.Entity<Employee>().HasQueryFilter(e => !e.IsDeleted);
    }

    public override async Task<int> SaveChangesAsync(CancellationToken ct = default)
    {
        // Set audit fields automatically on every save — no manual code in services.
        SetAuditFields();
        return await base.SaveChangesAsync(ct);
    }

    private void SetAuditFields()
    {
        foreach (var entry in ChangeTracker.Entries<IAuditableEntity>()
            .Where(e => e.State is EntityState.Added or EntityState.Modified))
        {
            entry.Entity.UpdatedAt = DateTime.UtcNow;
            if (entry.State == EntityState.Added)
                entry.Entity.CreatedAt = DateTime.UtcNow;
        }
    }
}
```

Never scatter Fluent API calls directly inside `OnModelCreating` for individual entities —
that's what `IEntityTypeConfiguration<T>` classes are for (see below). `OnModelCreating` should
stay short: assembly scan + genuinely cross-cutting concerns like global query filters.

## Fluent API — always over data annotations

**All** EF Core configuration uses Fluent API via `IEntityTypeConfiguration<T>` classes —
**never** data annotations on entity classes. `[Key]`, `[Column]`, `[MaxLength]`,
`[ForeignKey]`, `[Table]`, `[DatabaseGenerated]` etc. are EF-specific attributes that couple a
Domain entity to EF Core. The moment a Domain entity carries one of these, it has stopped
being a plain domain model and become an EF model — which breaks the layer boundary in
`efcore-project-structure`.

Keep entity classes completely clean — no `[Required]`, `[MaxLength]`, `[ForeignKey]`,
`[NotMapped]`, nothing. All of that configuration lives in the matching
`EntityTypeConfiguration` class in the Infrastructure layer.

```csharp
// WRONG — data annotations on a domain entity couple it to EF Core
public class Employee
{
    [Key]
    public int EmployeeId { get; set; }
    [Required, MaxLength(100)]
    public string FirstName { get; set; } = string.Empty;
    [Column(TypeName = "decimal(18,2)")]
    public decimal Salary { get; set; }
}

// CORRECT — clean domain entity, all EF config in the configuration class
public class Employee
{
    public int EmployeeId { get; set; }
    public string FirstName { get; set; } = string.Empty;
    public decimal Salary { get; set; }
    public int DepartmentId { get; set; }
    public Department Department { get; set; } = null!;
}

// Infrastructure/Persistence/Configurations/EmployeeConfiguration.cs
public class EmployeeConfiguration : IEntityTypeConfiguration<Employee>
{
    public void Configure(EntityTypeBuilder<Employee> builder)
    {
        builder.ToTable("Employees", schema: "hr");
        builder.HasKey(e => e.EmployeeId);

        builder.Property(e => e.FirstName)
            .IsRequired().HasMaxLength(100).HasColumnType("nvarchar(100)");

        // Always specify decimal precision — the default is driver-dependent
        builder.Property(e => e.Salary)
            .HasColumnType("decimal(18, 2)").IsRequired();

        // Restrict prevents accidental cascade-delete of employees when a dept is deleted
        builder.HasOne(e => e.Department)
            .WithMany(d => d.Employees)
            .HasForeignKey(e => e.DepartmentId)
            .OnDelete(DeleteBehavior.Restrict);

        // Add indexes for columns used in WHERE clauses or ORDER BY
        builder.HasIndex(e => e.Email).IsUnique();
        builder.HasIndex(e => new { e.DepartmentId, e.IsActive })
            .HasDatabaseName("IX_Employees_DeptId_IsActive");
    }
}
```

A companion hook (`check_efcore_antipatterns.py`) scans new/edited `.cs` files for the
unambiguous EF-only annotations (`Key`, `Column`, `ForeignKey`, `Table`, `DatabaseGenerated`,
`ConcurrencyCheck`, `Timestamp`, `InverseProperty`) outside a file that is itself an
`IEntityTypeConfiguration` implementation, and blocks the write. Write the Fluent API version
directly and this will never trigger.
