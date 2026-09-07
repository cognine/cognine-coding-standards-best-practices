---
name: openapi-swagger
description: Use when setting up or reviewing OpenAPI/Swagger configuration for a Web API or FastEndpoints project - Swashbuckle setup, security scheme definitions, or per-version documentation.
---

# OpenAPI / Swagger

Every API project must expose an OpenAPI specification — it's the
definitive, auto-generated documentation for consumers.

## Traditional Web API — Swashbuckle

- One `SwaggerDoc` per API version, with `Title`, `Version`, `Description`,
  and a `Contact`.
- Register the JWT Bearer security scheme so Swagger UI shows an
  **Authorize** button, and add a matching `SecurityRequirement`:

```csharp
options.AddSecurityDefinition("Bearer", new OpenApiSecurityScheme
{
    Name = "Authorization", Type = SecuritySchemeType.ApiKey,
    Scheme = "Bearer", BearerFormat = "JWT", In = ParameterLocation.Header,
    Description = "Enter: Bearer {your-jwt-token}"
});
options.AddSecurityRequirement(new OpenApiSecurityRequirement
{
    { new OpenApiSecurityScheme { Reference = new OpenApiReference
        { Type = ReferenceType.SecurityScheme, Id = "Bearer" } }, Array.Empty<string>() }
});
```

- Include the generated XML doc comments file
  (`options.IncludeXmlComments(...)`) so the `documentation-standards`
  XML comments actually surface in Swagger UI — a project with XML doc
  comments but no `IncludeXmlComments` call is silently wasting that
  effort.

## FastEndpoints — built-in Swagger integration

Use `FastEndpoints.Swagger` rather than adding Swashbuckle on top of
FastEndpoints (see the `approved-libraries` skill for why mixing the two
generators in one project isn't allowed). Security scheme and per-endpoint
docs come from the same `Description()` builder covered in
`documentation-standards`.

## Review checklist

- Is there exactly one OpenAPI generator in the project (Swashbuckle *or*
  FastEndpoints.Swagger), matching the project's chosen API style?
- Does the Swagger UI show an Authorize button (security scheme +
  requirement registered)?
- Is a separate Swagger document generated per API version?
