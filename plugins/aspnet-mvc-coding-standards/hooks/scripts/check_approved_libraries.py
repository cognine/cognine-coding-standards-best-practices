#!/usr/bin/env python3
"""
PreToolUse hook — Bash, Write, Edit, MultiEdit, create_file, str_replace.

Enforces Cognine ASP.NET Core MVC Coding Standards (Approved Libraries) when Claude:
  - runs `dotnet add [project] package <Name> [--version X]`, or
  - writes/edits a .csproj, Directory.Packages.props, or Directory.Build.props containing
    <PackageReference Include=...> / <PackageVersion Include=... Version=...>.

Three tiers:
  1. PROHIBITED (prohibited list) -> BLOCK, naming the approved replacement.
     Newtonsoft.Json is prohibited *by default*; it is allowed when the user has confirmed a
     third-party dependency needs it, signalled by either a NEWTONSOFT_JUSTIFIED=1 command prefix
     or a `newtonsoft-justified:` XML comment in the edited file.
  2. Approved package pinned BELOW its minimum version -> BLOCK.
  3. Not on the approved list and not one of the companions the standard itself references
     -> ALLOW with an informational note (it requires a security & licence review).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import read_payload, bash_command, file_change, run  # noqa: E402

# Approved table: package (lower) -> minimum version tuple
APPROVED_MIN = {
    "automapper.extensions.microsoft.dependencyinjection": (12, 0),
    "fluentvalidation.dependencyinjectionextensions": (11, 0),
    "microsoft.entityframeworkcore.sqlserver": (8, 0),
    "microsoft.aspnetcore.identity.entityframeworkcore": (8, 0),
    "serilog.aspnetcore": (8, 0),
    "serilog.enrichers.correlationid": (3, 0),
    "microsoft.aspnetcore.authentication.jwtbearer": (8, 0),
    "swashbuckle.aspnetcore": (6, 6),
    "microsoft.extensions.http.resilience": (8, 0),
    "stackexchange.redis": (2, 7),
    "testcontainers.mssql": (3, 8),
}

# Packages the standard's own samples/tooling sections rely on (no separate review needed).
COMPANIONS = {
    "automapper", "fluentvalidation", "fluentvalidation.aspnetcore",
    "microsoft.entityframeworkcore", "microsoft.entityframeworkcore.tools",
    "microsoft.entityframeworkcore.design", "microsoft.entityframeworkcore.relational",
    "xunit", "xunit.runner.visualstudio", "mstest", "mstest.testframework",
    "mstest.testadapter", "microsoft.net.test.sdk", "moq", "fluentassertions",
    "microsoft.aspnetcore.mvc.testing", "netarchtest.rules", "coverlet.collector",
    "coverlet.msbuild", "stylecop.analyzers", "roslynator.analyzers",
    "microsoft.codeanalysis.netanalyzers",
    "microsoft.extensions.diagnostics.healthchecks.entityframeworkcore",
    "aspnetcore.healthchecks.ui.client", "aspnetcore.healthchecks.uris",
    "aspnetcore.healthchecks.sqlserver", "aspnetcore.healthchecks.redis",
    "serilog", "serilog.sinks.applicationinsights", "serilog.enrichers.environment",
    "serilog.formatting.compact", "serilog.sinks.console", "serilog.settings.configuration",
    "azure.identity", "azure.extensions.aspnetcore.configuration.secrets",
    "microsoft.extensions.caching.stackexchangeredis",
    "microsoft.aspnetcore.identity.ui",
    "opentelemetry", "opentelemetry.extensions.hosting", "opentelemetry.instrumentation.aspnetcore",
    "opentelemetry.instrumentation.http", "opentelemetry.instrumentation.runtime",
    "opentelemetry.instrumentation.sqlclient", "opentelemetry.instrumentation.entityframeworkcore",
    "opentelemetry.exporter.opentelemetryprotocol", "azure.monitor.opentelemetry.aspnetcore",
    "microsoft.entityframeworkcore.inmemory", "microsoft.entityframeworkcore.sqlite",
}

# lower-case package -> (why prohibited, approved replacement)
PROHIBITED = {
    "entityframework": ("EntityFramework 6.x is prohibited", "EF Core 8 (Microsoft.EntityFrameworkCore.SqlServer)"),
    "log4net": ("log4net is prohibited", "Serilog (Serilog.AspNetCore)"),
    "microsoft.extensions.logging.log4net.aspnetcore": ("log4net is prohibited", "Serilog (Serilog.AspNetCore)"),
    "nlog": ("NLog is prohibited", "Serilog (Serilog.AspNetCore)"),
    "nlog.web.aspnetcore": ("NLog is prohibited", "Serilog (Serilog.AspNetCore)"),
    "nlog.extensions.logging": ("NLog is prohibited", "Serilog (Serilog.AspNetCore)"),
    "microsoft.aspnet.mvc": ("legacy ASP.NET MVC 5 — this standard targets ASP.NET Core on .NET 6/7/8",
                             "ASP.NET Core MVC (Microsoft.AspNetCore.App framework reference)"),
    "microsoft.aspnet.webapi.client": ("legacy System.Net.Http formatting stack",
                                       "IHttpClientFactory typed clients + System.Text.Json"),
}
NEWTONSOFT = {"newtonsoft.json", "microsoft.aspnetcore.mvc.newtonsoftjson"}

PACKAGE_FILES = (".csproj", "directory.packages.props", "directory.build.props")


def version_tuple(v: str):
    m = re.search(r"(\d+)(?:\.(\d+))?", v or "")
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2) or 0))


def from_dotnet_command(command: str):
    found = []
    for m in re.finditer(r"dotnet\s+add\s+(?:\S+\s+)?package\s+([A-Za-z0-9_.\-]+)([^&;|]*)", command):
        ver = re.search(r"(?:--version|-v)\s+(\S+)", m.group(2))
        found.append((m.group(1), ver.group(1) if ver else None))
    return found


def from_xml(text: str):
    found = []
    for m in re.finditer(r"<(PackageReference|PackageVersion)\b([^>]*)>", text or "", re.I):
        attrs = m.group(2)
        inc = re.search(r'\b(?:Include|Update)\s*=\s*"([^"]+)"', attrs)
        if not inc:
            continue
        ver = re.search(r'\bVersion\s*=\s*"([^"]+)"', attrs)
        found.append((inc.group(1), ver.group(1) if ver else None))
    return found


def evaluate(name: str, version, newtonsoft_ok: bool):
    key = name.lower()
    if key in NEWTONSOFT:
        if newtonsoft_ok:
            return None, (f'Note: "{name}" allowed via explicit justification (third-party '
                          "dependency requires it). Keep System.Text.Json as the default serialiser.")
        return (f'"{name}": Newtonsoft.Json is prohibited by default — use System.Text.Json. '
                "If a third-party dependency genuinely requires it, confirm with the user, then "
                "re-run with a NEWTONSOFT_JUSTIFIED=1 prefix or add an XML comment "
                "<!-- newtonsoft-justified: <reason> --> next to the reference."), None
    if key in PROHIBITED:
        why, repl = PROHIBITED[key]
        return f'"{name}": {why}. Use {repl} instead.', None
    if key in APPROVED_MIN:
        if version and not version.startswith("$("):
            vt = version_tuple(version)
            minimum = APPROVED_MIN[key]
            if vt and vt < minimum:
                return (f'"{name}" {version} is below the approved minimum '
                        f'(≥ {minimum[0]}.{minimum[1]}). Use {minimum[0]}.{minimum[1]} or later.'), None
        return None, None
    if key in COMPANIONS or key.startswith("microsoft.aspnetcore.") or key.startswith("microsoft.extensions."):
        return None, None
    return None, (f'Note: "{name}" is not on the approved library list. Check whether an '
                  "approved library already covers this need; otherwise it must pass a security "
                  "and licence review before adoption — tell the user.")


def main():
    payload = read_payload()
    candidates, newtonsoft_ok = [], False

    command = bash_command(payload)
    if command:
        candidates = from_dotnet_command(command)
        newtonsoft_ok = bool(re.search(r"\bNEWTONSOFT_JUSTIFIED=1\b", command))
    else:
        path, text, _ = file_change(payload)
        if not path or not path.lower().endswith(PACKAGE_FILES):
            sys.exit(0)
        candidates = from_xml(text)
        newtonsoft_ok = "newtonsoft-justified:" in (text or "").lower()

    if not candidates:
        sys.exit(0)

    blocked, notes = [], []

    # EF Core packages must all share one major version (checked against the file on disk too,
    # so a one-line Edit to Directory.Packages.props is compared with the rest of the file).
    if not command:
        ef = {}
        if os.path.isfile(path):
            try:
                for n, v in from_xml(open(path, encoding="utf-8", errors="ignore").read()):
                    if n.lower().startswith("microsoft.entityframeworkcore") and v:
                        ef[n.lower()] = (n, v)
            except Exception:
                pass
        for n, v in candidates:
            if n.lower().startswith("microsoft.entityframeworkcore") and v:
                ef[n.lower()] = (n, v)
        majors = {}
        for n, v in ef.values():
            vt = version_tuple(v)
            if vt and not v.startswith("$("):
                majors.setdefault(vt[0], []).append(f"{n} {v}")
        if len(majors) > 1:
            blocked.append("EF Core packages are on different major versions ("
                           + "; ".join(", ".join(x) for _, x in sorted(majors.items()))
                           + ") — keep every Microsoft.EntityFrameworkCore* package on the same major "
                           "(EF Core 10 for .NET 10).")
    for name, version in candidates:
        b, n = evaluate(name, version, newtonsoft_ok)
        if b:
            blocked.append(b)
        if n:
            notes.append(n)

    if blocked:
        sys.stderr.write(
            "Cognine ASP.NET Core MVC Coding Standards (Approved Libraries) blocked "
            "this change:\n" + "\n".join(f"  - {b}" for b in blocked) +
            "\n\nSee the mvc-approved-libraries skill for the full approved/prohibited list.\n"
        )
        sys.exit(2)
    if notes:
        print("\n".join(notes))
    sys.exit(0)


if __name__ == "__main__":
    run(main)
