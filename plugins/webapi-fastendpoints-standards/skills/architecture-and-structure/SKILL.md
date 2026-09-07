---
name: architecture-and-structure
description: Use when scaffolding a new ASP.NET Core Web API or FastEndpoints solution, adding a new project/folder, deciding where a class belongs, or choosing between traditional controllers and FastEndpoints. Covers Clean Architecture layering, the canonical folder structure, and the dependency rule between layers.
---

# Clean Architecture — Solution Structure

## Choosing Web API controllers vs FastEndpoints

Both are approved approaches. Help the person pick based on trade-offs, then
**do not mix them within a single project**:

| Factor | Traditional Controllers | FastEndpoints (REPR) |
|---|---|---|
| Class structure | Multiple actions per controller | One class per endpoint |
| Learning curve | Familiar to all .NET devs | Small additional investment |
| Discoverability | Controllers group related endpoints | Folder-per-feature |
| Validation wiring | Manual FluentValidation setup | Auto-wired by convention |
| OpenAPI | Swashbuckle + XML comments | Built-in via FastEndpoints.Swagger |
| Best for | Teams new to .NET, smaller APIs | Large APIs, SOLID-by-default teams |

If a project already has one style established, new endpoints should follow
it. Migrating from one style to the other is a deliberate, isolated
activity — see the `git-workflow` skill and the `/migrate-to-fastendpoints`
command, not an incremental drift.

## Project layout

A Web API solution mirrors a standard Clean Architecture layout, with the
API host project replacing an MVC web project as the outermost layer:

```
Solution/
├── <App>.Domain/          # Layer 1 — Entities, Interfaces, ValueObjects, Enums, Exceptions
├── <App>.Application/     # Layer 2 — Services, DTOs, Validators, Mappings, DependencyInjection.cs
├── <App>.Infrastructure/  # Layer 3 — Persistence, ExternalServices, Identity, DependencyInjection.cs
├── <App>.API/             # Layer 4 — Controllers/ OR Endpoints/, Contracts/, Middleware/, Filters/, Extensions/, Program.cs
└── <App>.Tests/           # Unit/, Integration/, Architecture/
```

Detailed API host structure:

```
<App>.API/
├── Controllers/v1/        # [Traditional]  or  Endpoints/<Feature>/  [FastEndpoints]
├── Contracts/
│   ├── Requests/           # HTTP-specific request shapes
│   └── Responses/          # HTTP-specific response shapes
├── Middleware/
├── Filters/
├── Extensions/
├── appsettings*.json
└── Program.cs
```

## The dependency rule

**API → Application → Domain.** Infrastructure implements Application
interfaces and is wired up only from the API host's composition root. No
inner layer may reference an outer layer:

- Domain must not reference Application, Infrastructure, or API.
- Application must not reference Infrastructure or API.
- API controllers/endpoints must not reference Infrastructure directly —
  only through Application interfaces.

When writing or reviewing code, check `using` statements and constructor
dependencies against this rule before anything else — a controller that
takes a concrete `HRDbContext` instead of an `IEmployeeRepository`/service
interface is a dependency-rule violation, not a minor style issue.

For CI-enforced verification, this project should include a NetArchTest
suite (see `<App>.Tests/Architecture/`) with tests like:

```csharp
Types.InAssembly(Domain)
    .Should().NotHaveDependencyOnAny(Application.Name, Infrastructure.Name, Api.Name)
    .GetResult().IsSuccessful.Should().BeTrue();
```

If a solution doesn't have this test project yet and you're setting up
architecture from scratch, propose adding one.

## Golden checks before finishing a change

- Does the new/changed class live in the layer that matches its
  responsibility (business rule → Application/Domain; HTTP shape →
  API/Contracts; data access → Infrastructure)?
- Would this change require an inner layer to `using` an outer layer's
  namespace? If yes, redesign it (extract an interface, invert the
  dependency).
- Is the project consistently one style (Controllers or FastEndpoints), not
  a mix?
