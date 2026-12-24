#!/usr/bin/env python3
"""
PreToolUse hook — Write, Edit, MultiEdit, create_file, str_replace.

Hard-blocks MVC architecture mistakes the Cognine ASP.NET Core MVC standard explicitly forbids:

  Thin Controller — a controller referencing a DbContext, repository, IUnitOfWork,
                    SqlConnection/SqlCommand, SmtpClient, EF Core, or the
                    Infrastructure namespace (controllers depend on services only).
  ViewModel       — controllers/ViewModels importing *.Domain.Entities; Razor views
                    whose @model is a domain entity or a DTO (views get ViewModels).
  Layer purity    — Domain code using EF Core / ASP.NET Core; Application code using
                    EF Core, ASP.NET Core HTTP/MVC types, SqlClient, or a service
                    locator (GetService/GetRequiredService).
  Migrations      — hand-editing files under Migrations/ ("never hand-edit").
  Prohibited      — WebClient / HttpWebRequest / WebRequest.Create, and `new HttpClient(`
                    outside tests (use IHttpClientFactory typed clients).
  Logging         — interpolated log messages (logger.LogX($"...")), and static
                    Serilog Log.X(...) / Log.Logger outside Program.cs.

Checks are deliberately narrow to keep false positives low.
Exit 0 -> allow. Exit 2 -> block; reason surfaced to Claude.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import read_payload, file_change, block, strip_line_comment, run  # noqa: E402

CTRL_FORBIDDEN = [
    (re.compile(r"\b\w*DbContext\b"), "DbContext"),
    (re.compile(r"\bI\w*Repository\b"), "a repository interface"),
    (re.compile(r"\bIUnitOfWork\b"), "IUnitOfWork"),
    (re.compile(r"\bnew\s+Sql(Connection|Command)\s*\("), "raw ADO.NET SQL"),
    (re.compile(r"\bSmtpClient\b"), "SmtpClient"),
    (re.compile(r"^\s*using\s+Microsoft\.EntityFrameworkCore\b"), "EF Core"),
    (re.compile(r"^\s*using\s+[\w.]*(?<!\.Web)\.Infrastructure\b[\w.]*\s*;"), "the Infrastructure layer"),
]
DOMAIN_ENTITIES_USING_RE = re.compile(r"^\s*@?using\s+[\w.]*\.Domain\.Entities\b")
VIEW_MODEL_ENTITY_RE = re.compile(r"^\s*@model\s+[\w.<>, ]*\.Domain\.Entities\.")
VIEW_MODEL_DTO_RE = re.compile(r"^\s*@model\s+[\w.<>, ]*Dto\b")

DOMAIN_FORBIDDEN_RE = re.compile(r"^\s*using\s+(Microsoft\.EntityFrameworkCore|Microsoft\.AspNetCore)\b")
APP_FORBIDDEN = [
    (re.compile(r"^\s*using\s+Microsoft\.EntityFrameworkCore\b"), "EF Core (belongs in Infrastructure)"),
    (re.compile(r"^\s*using\s+Microsoft\.AspNetCore\.(Http|Mvc)\b"), "ASP.NET Core HTTP/MVC types (belong in Web)"),
    (re.compile(r"\bHttpContext\b"), "HttpContext (use ICurrentUserService, implemented in Web)"),
    (re.compile(r"^\s*using\s+(Microsoft|System)\.Data\.SqlClient\b"), "SqlClient (data access belongs in Infrastructure)"),
    (re.compile(r"\.Get(Required)?Service\s*<"), "service locator — use constructor injection"),
]

LEGACY_HTTP_RE = re.compile(r"\b(new\s+WebClient\s*\(|HttpWebRequest\b|WebRequest\.Create\s*\()")
NEW_HTTPCLIENT_RE = re.compile(r"\bnew\s+HttpClient\s*\(")
INTERP_LOG_RE = re.compile(
    r"\.Log(Trace|Debug|Information|Warning|Error|Critical)\s*\(\s*(?:\w+\s*,\s*)?\$@?\"")
STATIC_SERILOG_RE = re.compile(r"(?<![\w.])Log\.(Logger|Information|Warning|Error|Debug|Fatal|Verbose|Write)\b")


def layer_from_path(path: str):
    """
    Infer the Clean Architecture layer from the PROJECT folder name (MyCompany.HR.Web/...),
    which takes precedence over sub-folders — so Web/Infrastructure/CurrentUserService.cs is Web.
    Falls back to a bare /domain/ /application/ ... folder segment.
    """
    p = "/" + path.lower()
    m = re.search(r"\.(domain|application|infrastructure|web|(?:unit|integration|architecture)?tests?)/", p)
    if m:
        return "tests" if "test" in m.group(1) else m.group(1)
    m = re.search(r"/(domain|application|infrastructure|web|tests?)/", p)
    if m:
        return "tests" if m.group(1).startswith("test") else m.group(1)
    return None


def scan_cs(path, text):
    findings = []
    low = path.lower()
    layer = layer_from_path(path)
    is_controller = "/controllers/" in low or bool(re.search(r"class\s+\w+Controller\s*:\s*Controller(Base)?\b", text))
    is_viewmodel = "/viewmodels/" in low or low.endswith("viewmodel.cs")
    is_program = os.path.basename(low) == "program.cs"
    is_test = layer == "tests" or "/tests/" in low or low.endswith("tests.cs")

    for n, raw in enumerate(text.splitlines(), 1):
        line = strip_line_comment(raw)
        if not line.strip():
            continue
        s = raw.strip()

        if is_controller and layer != "tests":
            for rx, what in CTRL_FORBIDDEN:
                if rx.search(line):
                    findings.append((n, s, f"controller depends on {what} — controllers are thin HTTP "
                                     "adapters that call service interfaces only"))
                    break

        if (is_controller or is_viewmodel) and DOMAIN_ENTITIES_USING_RE.search(line):
            findings.append((n, s, "controller/ViewModel imports Domain.Entities — never expose domain "
                             "entities to views; map Service DTO -> ViewModel"))

        if layer == "domain" and DOMAIN_FORBIDDEN_RE.search(line):
            findings.append((n, s, "Domain must be pure C# — no EF Core / ASP.NET Core"))

        if layer == "application":
            for rx, what in APP_FORBIDDEN:
                if rx.search(line):
                    findings.append((n, s, f"Application layer must not use {what}"))
                    break

        if LEGACY_HTTP_RE.search(line):
            findings.append((n, s, "WebClient/HttpWebRequest are prohibited — use IHttpClientFactory "
                             "with typed clients"))
        elif NEW_HTTPCLIENT_RE.search(line) and not is_test:
            findings.append((n, s, "`new HttpClient(...)` — register a typed client via "
                             "IHttpClientFactory (AddHttpClient<T>) instead"))

        if INTERP_LOG_RE.search(line):
            findings.append((n, s, "string-interpolated log message loses structure — use named "
                             "placeholders: LogInformation(\"Created {EmployeeId}\", id)"))

        if not is_program and STATIC_SERILOG_RE.search(line):
            findings.append((n, s, "static Serilog Log.* outside Program.cs — inject ILogger<T> via "
                             "the constructor"))
    return findings


def scan_cshtml(text):
    findings = []
    for n, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        if VIEW_MODEL_ENTITY_RE.search(raw) or DOMAIN_ENTITIES_USING_RE.search(raw):
            findings.append((n, s, "view bound to a domain entity — views receive a ViewModel "
                             "from Web/ViewModels"))
        elif VIEW_MODEL_DTO_RE.search(raw):
            findings.append((n, s, "view bound to a DTO — map the DTO to a ViewModel in the "
                             "controller; never pass DTOs directly to views"))
    return findings


def main():
    payload = read_payload()
    path, text, _ = file_change(payload)
    if not path:
        sys.exit(0)
    low = path.lower()

    if "/migrations/" in "/" + low and low.endswith(".cs"):
        block(f'Cognine ASP.NET Core MVC Coding Standards blocked this write to "{path}":',
              ["Files under Persistence/Migrations/ are EF auto-generated — never hand-edit "
               "Change the entity / IEntityTypeConfiguration<T> instead and run "
               "`dotnet ef migrations add <Name>` (or remove and regenerate the migration)."], "")

    if not text:
        sys.exit(0)
    if low.endswith(".cs"):
        findings = scan_cs(path, text)
    elif low.endswith(".cshtml"):
        findings = scan_cshtml(text)
    else:
        sys.exit(0)

    if findings:
        block(f'Cognine ASP.NET Core MVC Coding Standards blocked this write to "{path}" '
              "(architecture / logging anti-patterns):", findings,
              "Rewrite the offending line(s) and retry. See the mvc-controllers-viewmodels, "
              "mvc-architecture-design, mvc-project-structure and mvc-health-observability skills.")
    sys.exit(0)


if __name__ == "__main__":
    run(main)
